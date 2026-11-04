# React migration verification

## Scope

New React console and local Python API. Existing Streamlit files are retained,
but its server is stopped to release the DuckDB lock. No warehouse is deleted.

## Antislop Delivery Gate

- Hard gate PASS: native labelled controls, no invented user profiles or usage
  metrics, observed prices only, SEED rows excluded, source caveats visible.
- Accuracy PASS: cooking-oil unit matches the source catalog (kg); a mismatch is
  logged rather than converted. A price leaving a flat 30-day history is now
  flagged. Missing rainfall reads "belum lengkap", never `nan`.
- Data trust PASS: `silver.ingest_run` shows each source's last attempt, and a
  refresh whose price source returned zero rows is reported as failed.
- AI cycle PASS: a run with AI upgrades `rule-based-fallback` rows, and news is
  taken from the 7 days before the anomaly date.
- Responsive PASS: browser tests at 375, 768, 1440 px check every view for document
  overflow. Data tables scroll within their labelled region, not the whole page.
- Navigation PASS: six real views, mobile menu opens again after closing, Escape
  closes and returns focus to its opener. Keyboard focus is visible.
- Interactions PASS: search unmatched -> empty state; range -> 7 days; region,
  commodity and range selects -> changed series; CSV -> browser download;
  pagination -> next/previous with disabled boundaries.
- Forms PASS: empty question -> validation; submitted question -> SQL and result
  table; disclosure -> SQL visible. Browser result test uses an explicit mocked
  response; separate live `/api/ask` integration returned HTTP 200 and 5 rows.
- Refresh PASS: real `/api/refresh` returned 202, pipeline completed with NASA,
  Open-Meteo and BMKG source rows, snapshot last_success advanced. Browser test
  separately verifies refresh feedback and disabled in-progress button.
- States PASS: initial loading text; empty filter result; API 503 -> visible error
  with a retry button, and the sidebar connection dot switches to "Koneksi terputus".
- Accuracy PASS: the detail panel resolves "7 days earlier" by calendar date
  (previously row 8, which showed 12 Oct for a 21 Oct event instead of 14 Oct).
- Filter continuity PASS: region/commodity/range persist across Harga pangan and
  Cuaca & korelasi, survive reload via URL params, and can be reset.
- Mobile tables PASS: below 721 px the anomaly table becomes a card list; the
  latest-price table keeps four columns and moves the date under the price.
  No document overflow at 320, 375, 768, 1024 or 1440 px.
- Dialog PASS: focus enters the panel, Tab is trapped, Escape closes, background
  scroll is locked, and focus returns to the triggering button.

- Payload PASS: `/api/version` is polled every 15 s; the full snapshot is fetched
  only when `generated_at` changes. Browser test asserts one dashboard download
  across two polling intervals.
- Purpose gate PASS: reference-derived monochrome structure; muted olive wash
  ties background to food context; no pointer effects, image assets, fake avatars,
  marketing badges or decorative animations. Typography uses system fonts.
- Liveliness PASS: ENERGY 2 / RHYTHM 2 / MOTION 1. Black anomaly KPI is the focal
  point; metric strip, charts and table have distinct reading roles. Chart series
  render without entry animation so the 15-second data poll does not replay them.
- Build PASS: production Vite build, JS analytics tests, Python tests, browser
  interaction tests. Chart vendor split avoids one oversized application chunk.

## Known limits

- No nationwide price-accuracy claim: one operational price mirror, three weather
  sources with different semantics. NASA is an additional comparison, not a
  second verified retail price feed.
- Local server must stay running for daily 06:30 WIB refresh. Workflow artifacts
  do not synchronize themselves into a running local server.
- API is loopback-only and not ready for unauthenticated internet exposure.
- Lighthouse/Core Web Vitals were not measured. No performance score is claimed.
- Python test client emits one upstream Starlette/httpx deprecation warning.
