"use strict";

const el = id => document.getElementById(id);
const whole = new Intl.NumberFormat("en-US");
const money = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD"});
const dayFormat = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", timeZone: "UTC"});
const shortDay = day => dayFormat.format(new Date(day + "T00:00:00Z"));
const period = ([first, last]) => shortDay(first) + " – " + shortDay(last);
const rate = value => value == null ? "—" : value.toFixed(2) + "%";
const spend = cents => cents == null ? "—" : money.format(cents / 100);
const pageSize = 8;
let data;
let page = 0;
let controller;
let timer;
let initialized = false;

const icons = {
  requests: '<path d="M4 18V11m5 7V6m5 12V9m5 9V3"/>',
  error_rate: '<path d="M2 13h5l3-8 4 14 3-8h5"/>',
  cost_cents: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 10h18m-7 5h4"/>',
  increase: '<path d="m3 17 6-6 4 4 7-9m-6 0h6v6"/>',
  steady: '<path d="M3 13h5l3-6 3 10 3-5h4"/>'
};

function node(tag, content, className) {
  const item = document.createElement(tag);
  if (content != null) item.textContent = content;
  if (className) item.className = className;
  return item;
}

function icon(name) {
  const box = node("i");
  box.setAttribute("aria-hidden", "true");
  box.innerHTML = '<svg viewBox="0 0 24 24">' + icons[name] + '</svg>';
  return box;
}

// Split the line at missing observations so a gap never appears as zero.
function sparkline(key) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.classList.add("spark");
  svg.setAttribute("viewBox", "0 0 92 30");
  svg.setAttribute("aria-hidden", "true");
  const values = data.daily.map(d => d.observed_rows ? d[key] : null);
  const known = values.filter(v => v != null);
  if (!known.length) return svg;
  const min = Math.min(...known), max = Math.max(...known);
  let points = [];
  function drawSegment() {
    if (!points.length) return;
    const line = document.createElementNS(ns, "path");
    line.setAttribute("d", "M" + points.join(" L") + (points.length === 1 ? " h0.1" : ""));
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", "currentColor");
    line.setAttribute("stroke-width", "2.3");
    line.setAttribute("stroke-linecap", "round");
    line.setAttribute("stroke-linejoin", "round");
    svg.append(line);
    points = [];
  }
  values.forEach((value, index) => {
    if (value == null) { drawSegment(); return; }
    const x = values.length === 1 ? 46 : 2 + 88 * index / (values.length - 1);
    const y = max === min ? 15 : 27 - 24 * (value - min) / (max - min);
    points.push(x.toFixed(1) + " " + y.toFixed(1));
  });
  drawSegment();
  return svg;
}

function renderMetrics() {
  const t = data.totals, expected = data.expected_rows;
  const metrics = [
    ["requests", "Total requests", t.observed_rows ? whole.format(t.requests) : "—",
      t.observed_rows + " of " + expected + " records", "#24765c", "#e4f2e9"],
    ["error_rate", "Error rate", rate(t.error_rate),
      t.observed_rows ? whole.format(t.errors) + " errors" : "No observations", "#ad5923", "#fcebdc"],
    ["cost_cents", "Known spend", spend(t.cost_cents),
      t.known_cost_rows < expected ? "Partial · " + t.known_cost_rows + " of " + expected + " costs" : "USD · selected period", "#476db2", "#e7eefb"]
  ];
  el("metrics").replaceChildren(...metrics.map(([key, label, value, detail, accent, tint]) => {
    const card = node("article", null, "metric");
    card.style.setProperty("--accent", accent);
    card.style.setProperty("--tint", tint);
    const head = node("h2", null, "metric-head");
    head.append(icon(key), label);
    const foot = node("div", null, "metric-foot");
    foot.append(node("small", detail), sparkline(key));
    card.append(head, node("strong", value), foot);
    return card;
  }));
}

function renderFinding() {
  const f = data.finding, box = el("finding");
  const rising = f.status === "increase";
  const symbol = icon(rising ? "increase" : "steady");
  symbol.className = "insight-icon";
  box.classList.toggle("has-increase", rising);
  const copy = node("div", null, "insight-copy");
  let title = "Weekly reliability";
  let detail;
  if (rising) {
    title = f.service + " error rate rose " + f.change.toFixed(2) + " pp";
    detail = rate(f.previous) + " (" + period(f.periods[0]) + ") to " +
      rate(f.current) + " (" + period(f.periods[1]) + ").";
  } else {
    detail = {
      empty: "No services match this selection.",
      short: "Select at least seven days to compare weekly error rates.",
      incomplete: "Two complete seven-day windows with traffic are needed for comparison.",
      steady: "No increase of 0.50 percentage points or more among the " + f.eligible + " eligible service(s)."
    }[f.status];
  }
  copy.append(node("h2", title), node("p", detail));
  box.replaceChildren(symbol, copy);
  if (rising && el("service").value !== f.service) {
    const button = node("button", "Inspect " + f.service);
    button.onclick = () => { el("service").value = f.service; load(); };
    box.append(button);
  }
}

function renderTable() {
  const rows = data.rows, first = page * pageSize;
  el("rows").replaceChildren(...rows.slice(first, first + pageSize).map(r => {
    const tr = node("tr");
    const cells = [shortDay(r.date), r.service, r.region, whole.format(r.requests),
      whole.format(r.errors), rate(r.error_rate), r.p95_ms == null ? "—" : r.p95_ms + " ms", spend(r.cost_cents)];
    tr.append(...cells.map(value => node("td", value)));
    return tr;
  }));
  el("empty").hidden = rows.length > 0;
  el("page-info").textContent = rows.length ? (first + 1) + "–" + Math.min(first + pageSize, rows.length) + " of " + rows.length : "0 records";
  el("prev").disabled = page === 0;
  el("next").disabled = first + pageSize >= rows.length;
}

function render() {
  if (!initialized) {
    el("service").append(...data.services.map(s => new Option(s, s)));
    for (const id of ["from", "to"]) {
      el(id).min = data.bounds[0];
      el(id).max = data.bounds[1];
    }
    initialized = true;
  }
  [el("from").value, el("to").value] = data.dates;
  el("snapshot").textContent = "Snapshot · " + shortDay(data.bounds[1]) + ", " + data.bounds[1].slice(0, 4);
  el("period").textContent = period(data.dates) + ", " + data.dates[1].slice(0, 4);
  const services = new Set(data.rows.map(r => r.service)).size;
  el("table-caption").textContent = data.rows.length + " observations across " + services + (services === 1 ? " service" : " services");
  renderMetrics();
  renderFinding();
  const count = data.notes.length;
  el("quality").hidden = !count;
  el("quality").open = false;
  el("quality-title").textContent = count + (count === 1 ? " data quality note" : " data quality notes");
  el("notes").replaceChildren(...data.notes.map(n => node("li", shortDay(n.date) + " · " + n.service + " (" + n.region + ") — " + n.message)));
  renderTable();
}

async function load(defaults = false) {
  clearTimeout(timer);
  controller?.abort();
  controller = new AbortController();
  const params = new URLSearchParams();
  if (!defaults) {
    for (const [key, value] of new FormData(el("filters"))) {
      if (value || key === "from" || key === "to") params.set(key, value);
    }
  }
  el("results").setAttribute("aria-busy", "true");
  el("status").textContent = "Loading snapshot…";
  try {
    const response = await fetch("/api/usage?" + params, {signal: controller.signal});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not load the snapshot.");
    data = result;
    page = 0;
    render();
    el("status").textContent = "";
    el("results").hidden = false;
  } catch (err) {
    if (err.name === "AbortError") return;
    el("results").hidden = true;
    el("status").textContent = err.message;
    const retry = node("button", "Retry");
    retry.onclick = () => load(!initialized);
    el("status").append(retry);
  }
  el("results").setAttribute("aria-busy", "false");
}

el("filters").onsubmit = event => { event.preventDefault(); load(); };
for (const id of ["service", "from", "to"]) el(id).onchange = () => load();
el("q").oninput = () => { clearTimeout(timer); timer = setTimeout(() => load(), 160); };
el("reset-filters").onclick = () => { el("filters").reset(); load(true); };
el("prev").onclick = () => { if (page > 0) { page--; renderTable(); } };
el("next").onclick = () => { if ((page + 1) * pageSize < data.rows.length) { page++; renderTable(); } };
load(true);
