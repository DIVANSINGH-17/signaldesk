# Signaldesk

A morning dashboard for an operations lead reviewing the eight services in the supplied October 2026 usage snapshot. It opens on the latest seven days in the file. The summary, weekly reliability finding and daily records respond to the same service, date and search filters.

[Open the live dashboard](https://signaldesk-service-overview.pleasantbread32.chatgpt.site) · [View the live API](https://signaldesk-service-overview.pleasantbread32.chatgpt.site/api/usage)

## Run locally

From this directory, with Python 3.9 or later installed:

```sh
python3 app.py
```

Open <http://127.0.0.1:8000>. To use a different port, run `python3 app.py --port 8080`. Stop the server with Ctrl+C. All assets and data are local. The project uses the Python standard library and browser JavaScript.

## Check

```sh
python3 -m unittest -v
```

The opening view for October 24–30 shows **10,454,127 requests**, **62,655 errors (0.60%)** and **$3,974.71 known spend**. Search's request-weighted error rate rose from 0.84% the previous week to 2.70%. Select **Inspect search** to see the daily observations, or select October 19 alone to inspect the two coverage gaps. Reset restores the opening view.

## API and calculations

`app.py` serves the static page and `GET /api/usage` on loopback. The API accepts optional `from` and `to` dates (inclusive YYYY-MM-DD within the snapshot), an exact canonical `service`, and `q`, a case-insensitive substring of a service name or region. For example:

```text
/api/usage?service=search&from=2026-10-24&to=2026-10-30
```

Responses include the date bounds, all service options, filtered rows and daily totals, expected and observed record counts, quality notes and a weekly finding. Invalid filters return HTTP 400 with a JSON error. A valid search with no matches returns HTTP 200 with empty rows.

`usage.py` reads the file once at startup. Error rate is total errors divided by total requests, expressed as a percentage. Spend is summed in cents. P95 belongs to a single daily service/region observation. The three small charts show daily values within the selection.

For the trend, compare the seven calendar days ending on the selected end date with the preceding seven. A service must have complete observations in every matching region and positive traffic in each window. Surface the largest increase of at least 0.50 percentage points. Baseline history can precede the selection. Compute differences before rounding.

## Data decisions

| Observation | Treatment |
| --- | --- |
| Identical payments-api records on October 12 | Count once. |
| Two different measurements under the same normalized payments-api key on October 19 | Trim and lowercase names. Exclude both conflicting rows, and flag the separate missing web-gateway record. |
| Missing p95 on October 5 (media-resize) and October 15 (auth-api) | Show a dash for latency and retain other measurements. |
| Negative search cost on October 9 | Omit the amount from known spend and retain traffic and errors. Show partial cost coverage. |

The source file stays intact. Across the month there are 241 input rows and 238 usable daily observations. Coverage assumes every service/region pair in this snapshot reports daily across its date bounds. Open the data quality notes for the selected period to see the affected dates.

**One change with more time:** add a billing entry type so an adjustment or credit can be included in net spend with a documented sign convention.

## Hosted build

Run `python3 hosting/build.py` to generate `dist/server/index.js` for the hosted Worker. The build embeds the frontend, cleaned observations and weekly findings from the Python implementation. The Worker serves the dashboard and its filtered API. To update the live snapshot, rebuild and deploy the new version to Sites.
