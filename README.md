# NusaPulse

**Indonesian food prices, weather, and anomalies in one local analytics console.**

NusaPulse ingests daily retail food prices, compares them with gridded weather, flags unusual price moves, and keeps every source limitation visible. The React console is the primary interface; a Python pipeline and a small FastAPI server sit behind it.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-7-646CFF?logo=vite&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-1.5-FFF000?logo=duckdb&logoColor=black)
![Playwright](https://img.shields.io/badge/Playwright-tested-2EAD33?logo=playwright&logoColor=white)
![Local first](https://img.shields.io/badge/deployment-local--first-4e6140)

> **Status:** local-first project. The API binds to loopback and has no user authentication. Read [Before public deployment](#before-public-deployment) before exposing it.

## Screenshots

| Landing page | Console |
| --- | --- |
| ![Landing page](docs/screenshots/landing.png) | ![Console overview](docs/screenshots/console.png) |

## What it does

- Pulls daily retail prices for 21 Indonesian food commodities from the PIHPS mirror.
- Pulls historical weather from Open-Meteo and NASA POWER, and a short forecast from BMKG.
- Validates rows before they enter DuckDB, and quarantines bad records instead of dropping them silently.
- Flags a price when its 7-day change is at least 15% and it is outside its own 30-day range.
- Stores per-source ingestion attempts, so an empty response is visible instead of looking like stale data.
- Produces optional Gemini explanations as hypotheses with news links, never as proven causes.
- Serves a React console with filters, charts, source health, and an isolated text-to-SQL view.

## Why the data model is strict

- Prices, units, regions, and dates are stored separately. Incompatible rows are not averaged.
- Cooking oil is kept in **kg** because the source reports kg. A unit mismatch is logged, not converted silently.
- NASA POWER, Open-Meteo, and BMKG observations are preserved per source. BMKG is a forecast and never replaces historical weather.
- Live refreshes never create synthetic rows. `--seed` is an explicit offline mode with its own database.
- SEED rows are excluded from live analytics. When any live price exists, the mart is built from live rows only.

## Architecture

```mermaid
flowchart LR
    P[PIHPS mirror] --> E[Extractors]
    O[Open-Meteo] --> E
    N[NASA POWER] --> E
    B[BMKG forecast] --> E
    S[Bapanas adapter] --> E
    G[Google News RSS] --> E

    E --> V[Quality gate + entity resolver]
    V --> D[(DuckDB silver)]
    D --> M[Calendar-based mart]
    M --> A[FastAPI]
    A --> L[Landing page]
    A --> C[React console]
    A --> Q[Isolated Ask Data]
    Q --> AI[Gemini]
```

The warehouse has two layers:

- `silver`: validated source rows, reference tables, ingestion history, quarantine.
- `gold`: the commodity-weather mart, anomaly events, region and date dimensions.

DuckDB is intentionally single-writer storage. Run one API worker and stop other writers before running the CLI pipeline.

## Quick start

### Requirements

- Python 3.10 or newer
- Node.js 20.19 or newer, or 22.12 or newer
- Google Chrome, only for Playwright browser tests

### 1. Install

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm install
npm run build
```

### 2. Run

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Open:

- `http://localhost:8000` for the landing page
- `http://localhost:8000/app` for the console

DuckDB cannot be written while another process holds the warehouse open. Only one process may write to the warehouse at a time.

### 3. Fill the warehouse

The API schedules a refresh after 06:30 WIB while it is running. To refresh manually:

```powershell
.\.venv\Scripts\python.exe -m src.pipeline
```

The running API picks up warehouse changes from a manual pipeline run on its next poll. For offline fixtures, use a separate database so live rows are not replaced:

```powershell
$env:NUSAPULSE_DB = "$PWD\data\demo.duckdb"
.\.venv\Scripts\python.exe -m src.pipeline --seed --no-ai
Remove-Item Env:NUSAPULSE_DB
```

A seed run refuses to write into a warehouse that already contains live rows.

## Development

Keep the Python API running, then start Vite in another terminal:

```powershell
npm run dev
```

- `http://localhost:5173` for the landing page
- `http://localhost:5173/app` for the console

Vite proxies `/api` and `/photos` to the Python server and maps `/app` to `console.html`.

No API key belongs in React, `VITE_*` variables, the browser, or Git.

## Configuration

Create a gitignored `.env` from `.env.example`:

```dotenv
GEMINI_API_KEY=
GEMINI_MODEL=gemini-flash-lite-latest
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
NUSAPULSE_DB=
```

| Variable | Required | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | No | Enables AI explanations and Ask Data. Without it, the rule-based fallback is used. |
| `GEMINI_MODEL` | No | Overrides the model. The key must have access to it. |
| `TELEGRAM_BOT_TOKEN` | No | Sends pipeline summaries to Telegram. |
| `TELEGRAM_CHAT_ID` | No | Target chat for Telegram alerts. |
| `NUSAPULSE_DB` | No | Overrides the DuckDB file path. |

Never commit `.env`. It is ignored.

## Data sources

| Source | Used for | Limits |
| --- | --- | --- |
| PIHPS via `harga-pangan.fly.dev` | Historical retail prices | Unofficial mirror of Bank Indonesia. BI and the mirror are not independent sources. |
| Open-Meteo | Historical gridded weather | Model estimates, not local station measurements. Attribution required. |
| NASA POWER | Independent weather comparison | Gridded GEOS/POWER estimates with different resolution. |
| BMKG | Near-term forecast | Labelled forecast, never a replacement for historical weather. |
| Bapanas | Secondary price adapter | May return 401. Not shown as active unless rows exist. |
| Google News RSS | Context for explanations | Headlines are context, not proof of causation. |

`config/commodities_seed.csv` mirrors the 21 commodities in the PIHPS catalog. It is a local copy, not a live catalog fetch. Add a row and rerun the pipeline if the mirror adds a commodity.

## Anomaly rule

A price is flagged when:

1. its 7-day change is at least **15%**, and
2. its z-score against the previous 30 days is above **2.5**, or the previous 30 days were perfectly flat and the price left that level.

Flat history has no finite z-score, so the console shows **"Riwayat datar"** instead of a number. The rule is a fixed threshold, not a calibrated probability.

## Refresh and scheduling

- The API checks the schedule every minute and refreshes after **06:30 WIB**.
- `data/refresh_status.json` records the last successful price ingestion.
- A price refresh that returns no rows, or whose rows are all rejected, stays due so the 15-minute retry can run.
- `silver.ingest_run` records every attempt per source.
- The UI polls `/api/version` every 15 seconds and downloads the full snapshot only when it changes.
- Manual refresh has a five-minute cooldown.
- Failed scheduled ingestion retries after 15 minutes. Old data remains visible.
- The GitHub Actions ETL workflow produces an artifact. It does not synchronize itself into a running local API.

## AI and Ask Data

Daily dashboard refresh does not consume LLM credits. Run the pipeline without `--no-ai` to create or upgrade explanations:

```powershell
.\.venv\Scripts\python.exe -m src.pipeline
```

- Explanations are hypotheses with source links. Confidence scores are model output, not calibrated probabilities.
- News headlines come from the 7 days before the anomaly date.
- Ask Data runs only in the React console.
- Model SQL executes against isolated in-memory DuckDB copies of `gold` plus the commodity dimension.
- Files, network, and extensions are disabled. One `SELECT` is allowed.
- Execution is bounded to 15 seconds, results to 200 rows, and memory to 256 MB.
- The API key is never returned to the browser.

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm test
npm run build
npm run test:e2e
```

Start the API before `npm run test:e2e`. Browser tests use installed Google Chrome. Set `NUSAPULSE_URL` to test another base URL.

The suite covers:

- Pipeline resilience: empty sources, seed mode, failed refresh scheduling, forecast separation, SEED isolation, changed anomaly numbers.
- Quality gate: bad IDs, unknown regions, price and humidity ranges.
- SQL guardrail and API behavior.
- Browser flows at 375, 768, 1024, and 1440 px: navigation, mobile menu, Escape, filters, back button, empty states, CSV download, refresh feedback, anomaly detail, snapshot polling, and document overflow.

Live Gemini generation is an integration check, not simulated as fact.

## Project structure

```text
.
├── src/
│   ├── api.py                 FastAPI app, scheduler, snapshot cache, isolated Ask Data
│   ├── pipeline.py            Extract, validate, load, mart, optional explanations
│   ├── db.py                  DuckDB connection, schema bootstrap, warehouse lock
│   ├── extractors/            PIHPS, Open-Meteo, NASA POWER, BMKG, Bapanas, news
│   ├── transformers/          Entity resolution, quality gate, calendar statistics
│   ├── ai_engine/             Gemini client and SQL guardrail
│   └── loaders/               Bronze parquet archive
├── sql/                       Silver and gold schema
├── web/
│   ├── landing.jsx            Landing page entry
│   ├── main.jsx               Console UI
│   ├── analytics.js           Pure date, filter, and correlation helpers
│   └── styles.css             Console styles
├── config/                    Reference CSV files and settings
├── tests/                     Python and Playwright tests
├── docs/                      Verification notes and screenshots
├── public/                    Favicon and robots.txt
├── assets/                    Credited market photographs
└── .github/workflows/         CI and daily ETL workflows
```

## Design notes

- `DESIGN.md` records the visual direction, palette, typography, and dials.
- The landing page and console share one product mark and one API.
- Market photographs are Creative Commons images, credited in the footer and in `assets/credits.json`. None is presented as a customer or as the product.
- The interface uses native controls and visible keyboard focus.
- Motion stops under `prefers-reduced-motion`.

## Before public deployment

The API is loopback-only and unauthenticated. Before exposing it:

- Add authentication and authorization.
- Add per-user rate limits and an AI budget.
- Set deployment-specific allowed origins and hosts.
- Serve over HTTPS.
- Add health checks, backup, and restore procedures.
- Use a database and job runner that support multi-worker writes, or keep a single writer.

Do not expose the current API to the internet as-is.

## Known limits

- One operational retail price feed. Weather sources do not verify prices.
- DuckDB is local, single-writer storage.
- Retention and archive automation are not implemented.
- BPS macro indicators are not implemented.
- No nationwide or multi-source price verification is claimed.
- Zoom, screen readers, and iOS Safari have not been fully tested. No WCAG conformance is claimed.
- Lighthouse and Core Web Vitals were not measured. No performance score is claimed.

## Contributing

1. Create a branch.
2. Keep changes inside the existing pipeline and UI patterns.
3. Add a regression test for behavior that can fail.
4. Run the Python, JavaScript, build, and browser checks.
5. Do not commit `.env`, `secrets.toml`, databases, or build output.

## Credits

Market photographs are listed in `assets/credits.json` with creator, licence, and source page. The landing page footer repeats the required attribution.

## License

No licence file has been added yet. Add one before redistributing or accepting external contributions.
