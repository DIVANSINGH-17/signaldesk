"""Prepare one read-only snapshot and answer dashboard queries."""
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby

DAY = timedelta(days=1)


def days(start, end):
    return [(start + i * DAY).isoformat() for i in range((end - start).days + 1)]


def error_rate(errors, requests):
    return 100 * errors / requests if requests else None


def summarize(rows):
    requests = sum(r["requests"] for r in rows)
    errors = sum(r["errors"] for r in rows)
    costs = [r["cost_cents"] for r in rows if r["cost_cents"] is not None]
    return dict(requests=requests, errors=errors, error_rate=error_rate(errors, requests),
                cost_cents=sum(costs) if costs else None, known_cost_rows=len(costs),
                observed_rows=len(rows))


def parse_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Enter dates in YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("Enter a valid calendar date.") from None


class Snapshot:
    @classmethod
    def load(cls, path):
        with path.open(encoding="utf-8") as source:
            return cls(json.load(source, parse_float=Decimal))

    def __init__(self, records):
        groups = defaultdict(list)
        for record in records:
            service = record["service"].strip().lower()
            key = record["date"], service, record["region"]
            groups[key].append({**record, "service": service})
        if not groups:
            raise ValueError("The snapshot is empty.")
        self.first = parse_date(min(groups)[0])
        self.last = parse_date(max(groups)[0])
        self.pairs = sorted({(service, region) for _, service, region in groups})
        self.services = sorted({service for service, _ in self.pairs})
        self.rows = []
        self.notes = []
        for day in days(self.first, self.last):
            for service, region in self.pairs:
                identity = dict(date=day, service=service, region=region)
                matches = groups.get((day, service, region), [])
                messages = []
                if not matches:
                    messages.append("No record supplied.")
                elif any(r != matches[0] for r in matches[1:]):
                    messages.append("Conflicting measurements. Both records excluded.")
                else:
                    r = matches[0]
                    if len(matches) > 1:
                        messages.append("Identical duplicate counted once.")
                    if r["p95_ms"] is None:
                        messages.append("Latency unavailable. Other measurements retained.")
                    cost = r["cost_usd"]
                    cents = None
                    if cost < 0:
                        messages.append("Negative amount excluded from known spend.")
                    else:
                        cents = int(Decimal(str(cost)) * 100)
                    self.rows.append(dict(**identity, requests=r["requests"], errors=r["errors"],
                                          p95_ms=r["p95_ms"], cost_cents=cents,
                                          error_rate=error_rate(r["errors"], r["requests"])))
                self.notes.extend(dict(**identity, message=m) for m in messages)

    def query(self, params):
        default_start = max(self.first, self.last - 6 * DAY)
        start = parse_date(params.get("from", default_start.isoformat()))
        end = parse_date(params.get("to", self.last.isoformat()))
        if start > end:
            raise ValueError("Start date must be on or before end date.")
        if start < self.first or end > self.last:
            raise ValueError(f"Choose dates between {self.first} and {self.last}.")
        service = params.get("service", "").lower().strip()
        if service and service not in self.services:
            raise ValueError("Choose a service from this snapshot.")
        term = params.get("q", "").strip().casefold()
        pairs = {(s, r) for s, r in self.pairs if (not service or service == s)
                 and (term in s.casefold() or term in r.casefold())}
        history = [r for r in self.rows if (r["service"], r["region"]) in pairs]
        selected_days = days(start, end)
        selected = set(selected_days)
        rows = [r for r in history if r["date"] in selected]
        by_day = {d: list(group) for d, group in groupby(rows, key=lambda r: r["date"])}
        notes = [n for n in self.notes if n["date"] in selected and (n["service"], n["region"]) in pairs]
        return dict(services=self.services, bounds=[self.first.isoformat(), self.last.isoformat()],
                    dates=[start.isoformat(), end.isoformat()], totals=summarize(rows),
                    expected_rows=len(pairs) * len(selected), notes=notes,
                    daily=[dict(date=d, **summarize(by_day.get(d, []))) for d in selected_days],
                    rows=sorted(rows, key=lambda r: r["date"], reverse=True),
                    finding=find_trend(history, pairs, start, end))


def find_trend(history, pairs, start, end):
    if not pairs:
        return dict(status="empty")
    if (end - start).days < 6:
        return dict(status="short")
    periods = [days(end - 13 * DAY, end - 7 * DAY), days(end - 6 * DAY, end)]
    eligible = 0
    worst = None
    for service in sorted({s for s, _ in pairs}):
        region_count = sum(s == service for s, _ in pairs)
        rates = []
        for period in periods:
            rows = [r for r in history if r["service"] == service and r["date"] in period]
            if len(rows) != 7 * region_count:
                break
            rate = summarize(rows)["error_rate"]
            if rate is None:
                break
            rates.append(rate)
        if len(rates) < 2:
            continue
        eligible += 1
        change = rates[1] - rates[0]
        if change >= 0.5 and (worst is None or change > worst["change"]):
            worst = dict(service=service, previous=rates[0], current=rates[1], change=change)
    result = dict(status="increase" if worst else ("steady" if eligible else "incomplete"),
                  periods=[[p[0], p[-1]] for p in periods], eligible=eligible)
    return {**result, **(worst or {})}
