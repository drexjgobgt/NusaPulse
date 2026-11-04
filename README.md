# NusaPulse

React dashboard + Python data pipeline for Indonesian food prices, weather, and
anomaly analysis. The React console replaces Streamlit as the primary UI.

## Run locally (PowerShell)

Dependencies are installed in `.venv`, not your global Python.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm install
npm run build
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Open **http://localhost:8000** for the landing page and
**http://localhost:8000/app** for the console. Stop the old Streamlit server first:
DuckDB cannot be written while another process holds the warehouse open. Use one
API worker.

For React development, keep the Python API running and use another terminal:

```powershell
npm run dev
```

Open http://localhost:5173 for the landing page and http://localhost:5173/console.html
for the console. Vite proxies `/api` to the Python server. No API key belongs in
React, `VITE_*` variables, the browser, or Git.

If `.venv` does not exist: `python -m venv .venv`, then install requirements.

## Data and attribution

| Source | Used for | Limits |
| --- | --- | --- |
| PIHPS via harga-pangan.fly.dev | Historical retail prices | Unofficial mirror of Bank Indonesia. BI + mirror are not two independent sources. |
| Open-Meteo | Historical and recent gridded weather | Model estimates, not local station measurements. Follow Open-Meteo licensing and attribution. |
| NASA POWER | Independent weather-model comparison | Gridded GEOS/POWER estimates. Resolution and availability differ from Open-Meteo. |
| BMKG | Near-term forecast | Forecast is labelled and does not replace historical estimates. |
| Bapanas | Secondary food-price adapter | Currently may return 401. Not advertised as active unless rows exist. |
| Google News RSS | Context for AI explanations | Headlines are context, not proof of causation. |

NASA/Open-Meteo/BMKG observations are preserved by source in
`silver.weather_source_observations`. The dashboard provides a comparison view.
There is **no unvalidated averaging of incompatible prices, locations, or sources**.

`config/commodities_seed.csv` mirrors the 21 commodities published by the PIHPS
catalog endpoint (6 rice grades, 2 beef grades, 3 cooking-oil types, 2 sugar
types, chicken, eggs, shallots, garlic, 2 red chillies, 2 cayenne grades). The
list is a local copy, not a live catalog fetch: if the mirror adds a commodity,
add the row and re-run the pipeline. `base_price` is used only by `--seed`.

The mirror reports every commodity including cooking oil in **kg**, so the
catalog now stores kg. A parser keeps the source unit per row; if it ever
disagrees with the catalog, the pipeline logs the mismatch instead of converting
kg to litre silently.

Live mode never silently creates synthetic data. An unavailable source leaves
existing data in place. Explicit offline fixtures remain available:

```powershell
# Use a separate DB to avoid replacing live observations with fixtures.
$env:NUSAPULSE_DB = "$PWD\data\demo.duckdb"
.\.venv\Scripts\python.exe -m src.pipeline --seed --no-ai
Remove-Item Env:NUSAPULSE_DB
```

React excludes SEED price rows from live analytics, and the mart itself is built
from live rows only whenever any live price exists, so a synthetic history cannot
create a "live" anomaly. Historical data from the earlier Streamlit prototype is
retained, not deleted by this migration.

## Refresh and scheduling

- The API checks the daily schedule every minute and refreshes after **06:30 WIB**.
- `data/refresh_status.json` records the last *successful price* ingestion. A price
  refresh that came back empty, or whose rows were all rejected, stays due so the
  15-minute retry can run; an older observation date alone does not cause endless
  refreshes.
- `silver.ingest_run` records every attempt per source, so an empty response is
  visible in the UI instead of looking like stale data. A refresh where the price
  source returned nothing is reported as failed even when weather succeeded.
- The UI polls `/api/version` (a few hundred bytes) every 15 seconds and downloads
  the full snapshot only when it actually changed.
- If the server was off, it catches up on startup. It cannot run while the
  computer/server is off; an always-on deployment or external scheduler is needed.
- Manual refresh has a five-minute cooldown.
- Failed scheduled ingestion retries after 15 minutes. Old data remains visible.
- GitHub Actions has a separate daily workflow. It produces an artifact; that
  artifact does **not** automatically synchronize with a locally running API.

## AI

Set `GEMINI_API_KEY` in the gitignored root `.env`. CLI and API both load it.
The optional `GEMINI_MODEL` chooses a model available to the key.

Daily dashboard refresh does not consume LLM credits. To produce new explanations:

```powershell
# Stop the API before running a second warehouse writer.
.\.venv\Scripts\python.exe -m src.pipeline
```

Running with AI also **upgrades** rows that were previously stored as
`rule-based-fallback`, capped by `MAX_AI_CALLS` per run; it no longer skips them
forever. News headlines are taken from the 7 days *before* the anomaly date, not
from the day the pipeline runs.

Explanations are hypotheses with source links. Confidence scores are generated by
the model, not calibrated probabilities. A correlation does not prove causation.

Explain Data runs only in the React console: the model's SQL executes against isolated
in-memory DuckDB copies of gold plus the commodity dimension. Files, network and
extensions are disabled, one SELECT is allowed, execution is bounded to 15 seconds,
results to 200 rows, memory to 256 MB. The configured key is never returned to React,
and each generation has its own total deadline. The legacy Streamlit console no longer
runs model SQL; it points at `/app` instead.

**Local-use boundary:** API binds to loopback. Before public deployment, add user
authentication, per-user rate limits and deployment-specific allowed origins.
Do not expose this unauthenticated local API to the internet as-is.

## Anomaly rule

A price is flagged when its weekly change is at least 15% **and** either its
z-score against the previous 30 days exceeds 2.5, or the previous 30 days were
perfectly flat and the price moved off that flat level. Flat history has no
finite z-score, so the UI shows "Riwayat datar" instead of a number. The rule is
a fixed threshold, not a calibrated probability.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm test
npm run build
# Start the API first; browser tests use installed Google Chrome.
npm run test:e2e
```

Playwright uses `NUSAPULSE_URL` when set (for example a test server on another port),
otherwise `http://127.0.0.1:8000`.

Browser tests cover 375, 768, 1024 and 1440 px: the landing page and console
navigation, mobile menu
reopening, Escape, empty search, calendar ranges, form validation, query result
rendering, the latest-price table, the data-health panel, anomaly detail, filter
persistence, snapshot polling behaviour, and document overflow. The query-rendering
browser test mocks a single response; live Gemini generation is a separate
integration check, not simulated as fact.

## Landing page

`/` is the landing page, `/app` is the console. They are two Vite entries sharing one
API. The landing page reads `/api/summary`, a small payload with counts, the latest
date, four real anomaly rows, and one stored AI summary. It never downloads the full
price history.

The page is built as an editorial dark composition, but its content is the product:
the latest stored anomaly rows with their own dates, the limits of each source, and
the anomalies the rule can miss. Market photographs are Creative Commons images of
Indonesian markets, credited in the footer and in `assets/credits.json`; none is
presented as a customer or as the product. Prices, units, and dates
come from the warehouse at request time, so nothing on the page is invented.

Deliberate exceptions in the design gate: the page has no video (no honest clip of
these markets was found and licensed here), and motion is suppressed in the
`prefers-reduced-motion` run the inspector performs, which is the intended
accessibility behaviour.

## Frontend behaviour worth knowing

- **Filters are shared and shareable.** Region, commodity and range live in the
  URL (`?wilayah=&komoditas=&rentang=`) and survive switching between Harga
  pangan and Cuaca & korelasi, reloads, and the back button (filter changes push a
  history entry; Back restores the previous selection).
- **Two tables, two jobs.** Ringkasan ranks the newest anomalies; Harga pangan
  shows one row per region-commodity pair at its own latest date, sortable, with
  a click through to the filtered trend chart. Below 721 px the anomaly table
  becomes a card list instead of a horizontally clipped table.
- **Detail panel** matches the calendar date seven days earlier (not "eight rows
  back"), traps focus, locks background scroll, closes on Escape and returns
  focus to the button that opened it.
- **Connection vs. refresh vs. freshness are separate signals.** The sidebar dot
  reflects API reachability, the notice reports a refresh's progress and result,
  and Sumber data reports per-source ingestion status and dates.
- Text sizes are larger than the original prototype: 13 px table data, 12 px
  column headers, 12 px KPI labels. No WCAG conformance is claimed; zoom, screen
  readers and iOS Safari were not tested.

## Structure

```
web/landing.jsx      Landing page entry (dark editorial, real warehouse numbers)
web/landing.css      Landing styles and motion
web/main.jsx         Console UI, charts, native controls, responsive styles
src/api.py           Local API, snapshot refresh, daily scheduler, isolated Ask Data
src/pipeline.py      Ingestion, validation, upserts, analytics, optional explanations
src/extractors/      PIHPS, Open-Meteo, NASA POWER, BMKG, Bapanas, news
src/transformers/    Entity resolution, quality gate, calendar-based statistics
sql/                Silver and gold schema
tests/              Python and browser tests
dashboard/          Legacy Streamlit UI (retained for compatibility)
```

Deliberate ceilings: DuckDB is single-writer local storage; use Postgres before
multi-worker hosting. Retention/archive automation and BPS macro indicators are
not implemented. This project does not claim nationwide or multi-source price
verification when only one operational retail price feed is available.
