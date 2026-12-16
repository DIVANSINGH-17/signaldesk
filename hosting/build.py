"""Build the hosted Worker using the same cleaned snapshot as the Python server."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import ASSETS
from usage import Snapshot, days


def build():
    snapshot = Snapshot.load(ROOT / "service-usage.json")
    # For each service, precompute the weekly finding with the Python API. The
    # matching region string can narrow the scope when a service spans regions.
    findings = {}
    for service in snapshot.services:
        regions = [r for s, r in snapshot.pairs if s == service]
        # A substring search can select all regions or any subset matched by a
        # substring of one of their names. Store each distinct scope only once.
        terms = {r[i:j] for r in regions for i in range(len(r)) for j in range(i + 1, len(r) + 1)}
        scopes = {tuple(regions): ""}
        for term in terms:
            if term not in service:
                scopes.setdefault(tuple(r for r in regions if term in r), term)
        for scope, term in scopes.items():
            key = json.dumps([service, *scope], separators=(",", ":"))
            findings[key] = {
                end: snapshot.query({"service": service, "q": term,
                                     "from": snapshot.first.isoformat(), "to": end})["finding"]
                for end in days(snapshot.first, snapshot.last)
            }
    payload = dict(days=days(snapshot.first, snapshot.last), pairs=snapshot.pairs,
                   services=snapshot.services, rows=snapshot.rows, notes=snapshot.notes,
                   findings=findings)
    assets = {route: [mime, (ROOT / "static" / name).read_text(encoding="utf-8")]
              for route, (name, mime) in ASSETS.items()}
    output = ROOT / "dist" / "server" / "index.js"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as bundle:
        for name, value in [("snapshot", payload), ("assets", assets)]:
            bundle.write(f"const {name} = {json.dumps(value, separators=(',', ':'))};\n")
        bundle.write((ROOT / "hosting" / "worker.mjs").read_text(encoding="utf-8"))


if __name__ == "__main__":
    build()
