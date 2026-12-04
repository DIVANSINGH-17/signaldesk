// The build embeds the cleaned snapshot, weekly findings and frontend assets.
function summarize(rows) {
  let requests = 0, errors = 0, cents = 0, known = 0;
  for (const row of rows) {
    requests += row.requests;
    errors += row.errors;
    if (row.cost_cents !== null) {
      cents += row.cost_cents;
      known++;
    }
  }
  return {requests, errors, error_rate: requests ? 100 * errors / requests : null,
    cost_cents: known ? cents : null, known_cost_rows: known, observed_rows: rows.length};
}

function weeklyFinding(pairs, selectedDays, end) {
  if (!pairs.length) return {status: "empty"};
  if (selectedDays.length < 7) return {status: "short"};
  let worst, periods, eligible = 0;
  for (const service of new Set(pairs.map(([name]) => name))) {
    const regions = pairs.filter(([name]) => name === service).map(([, region]) => region);
    const result = snapshot.findings[JSON.stringify([service, ...regions])][end];
    eligible += result.eligible;
    periods = result.periods;
    if (result.status === "increase" && (!worst || worst.change < result.change)) worst = result;
  }
  return {...worst, status: worst ? "increase" : eligible ? "steady" : "incomplete", periods, eligible};
}

function query(params) {
  const allowed = new Set(["from", "to", "service", "q"]);
  for (const key of params.keys()) {
    if (!allowed.delete(key)) throw Error("Use from, to, service and q at most once each.");
  }
  const {days, services} = snapshot;
  const bounds = [days[0], days.at(-1)];
  const start = params.get("from") ?? days[Math.max(0, days.length - 7)];
  const end = params.get("to") ?? bounds[1];
  for (const value of [start, end]) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) throw Error("Enter dates in YYYY-MM-DD format.");
    const date = new Date(value + "T00:00:00Z");
    if (isNaN(date) || date.toISOString().slice(0, 10) !== value) throw Error("Enter a valid calendar date.");
  }
  if (start > end) throw Error("Start date must be on or before end date.");
  if (start < bounds[0] || end > bounds[1]) throw Error("Choose dates between " + bounds.join(" and ") + ".");
  const service = (params.get("service") || "").trim().toLowerCase();
  if (service && !services.includes(service)) throw Error("Choose a service from this snapshot.");
  const term = (params.get("q") || "").trim().toLowerCase();
  const matches = (name, region) => (!service || name === service) &&
    (name.includes(term) || region.toLowerCase().includes(term));
  const pairs = snapshot.pairs.filter(([s, r]) => matches(s, r));
  const inRange = day => start <= day && day <= end;
  const selected = days.filter(inRange);
  const include = row => inRange(row.date) && matches(row.service, row.region);
  const rows = snapshot.rows.filter(include).sort((a, b) => b.date.localeCompare(a.date));
  return {services, bounds, dates: [start, end], totals: summarize(rows), expected_rows: pairs.length * selected.length,
    notes: snapshot.notes.filter(include), daily: selected.map(date => ({date, ...summarize(rows.filter(r => r.date === date))})),
    rows, finding: weeklyFinding(pairs, selected, end)};
}

export default {
  fetch(request) {
    const {pathname, searchParams} = new URL(request.url);
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response(null, {status: 405, headers: {Allow: "GET, HEAD"}});
    }
    let response;
    if (pathname === "/api/usage") {
      try {
        response = Response.json(query(searchParams));
      } catch (error) {
        response = Response.json({error: error.message}, {status: 400});
      }
    } else if (Object.hasOwn(assets, pathname)) {
      const [mime, text] = assets[pathname];
      response = new Response(text, {headers: {"Content-Type": mime + "; charset=utf-8"}});
    } else {
      response = new Response("Page not found", {status: 404});
    }
    return request.method === "HEAD" ? new Response(null, response) : response;
  }
};
