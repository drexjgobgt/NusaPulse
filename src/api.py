"""Local React API. A single worker owns warehouse refreshes; browsers receive snapshots."""
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
import logging
import threading
from pathlib import Path
from urllib.parse import urlsplit

import duckdb
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import settings
from src import db, pipeline
from src.ai_engine import gemini

log = logging.getLogger(__name__)
WIB = timezone(timedelta(hours=7))
STATUS_FILE = settings.DATA_DIR / "refresh_status.json"
DIST = settings.ROOT / "dist"
warehouse_lock = db.warehouse_lock
refresh_lock = threading.Lock()
stop_event = threading.Event()
snapshot = None
snapshot_db_stamp = None
snapshot_lock = threading.Lock()
refresh_status = {"running": False, "last_success": None, "last_error": None}
last_attempt = None


def records(frame):
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def load_snapshot():
    if not settings.DB_PATH.exists():
        return {"prices": [], "events": [], "weather": [], "sources": [], "quarantine": 0}
    with warehouse_lock, db.connect(read_only=True) as con:
        prices = con.execute("""
            SELECT m.*, r.regency_name, r.province_name, r.latitude, r.longitude,
                   c.commodity_name, c.standard_unit, c.category AS commodity_category, p.source_system AS price_source,
                   w.source_system AS weather_source, w.weather_condition_code AS weather_kind,
                   w.temp_avg_c, w.humidity_pct
            FROM gold.fact_commodity_weather_mart m
            JOIN gold.dim_region r USING (regency_bps_code)
            JOIN silver.ref_commodities c USING (commodity_id)
            JOIN silver.silver_food_prices p USING (regency_bps_code, commodity_id, observation_date)
            LEFT JOIN silver.silver_weather_daily w USING (regency_bps_code, observation_date)
            ORDER BY m.observation_date
        """).df()
        events = con.execute("""
            SELECT e.*, r.regency_name, c.commodity_name
            FROM gold.fact_anomaly_events e
            JOIN gold.dim_region r USING (regency_bps_code)
            JOIN silver.ref_commodities c USING (commodity_id)
            JOIN gold.fact_commodity_weather_mart m
              USING (regency_bps_code, commodity_id, observation_date)
            WHERE m.is_anomaly ORDER BY e.observation_date DESC
        """).df()
        weather_table = con.execute("""SELECT count(*) FROM information_schema.tables
            WHERE table_schema='silver' AND table_name='weather_source_observations'""").fetchone()[0]
        weather = con.execute("""
            SELECT w.*, r.regency_name FROM silver.weather_source_observations w
            JOIN gold.dim_region r USING (regency_bps_code)
            ORDER BY observation_date
        """).df() if weather_table else None
        sources = con.execute("""
            SELECT source_system, count(*) AS rows, max(observation_date) AS latest_date,
                   'harga' AS domain FROM silver.silver_food_prices GROUP BY source_system
            UNION ALL
            SELECT source_system, count(*), max(observation_date), 'cuaca'
            FROM silver.silver_weather_daily GROUP BY source_system
        """).df()
        runs = con.execute("""
            SELECT run_at, domain, source_system, rows_fetched, rows_valid, latest_date, status
            FROM silver.ingest_run
            QUALIFY row_number() OVER (PARTITION BY domain, source_system ORDER BY run_at DESC) = 1
            ORDER BY domain, source_system
        """).df()
        coverage = con.execute("""
            SELECT count(DISTINCT commodity_id) AS commodities,
                   count(DISTINCT regency_bps_code) AS regions,
                   max(observation_date) AS latest_date
            FROM silver.silver_food_prices WHERE source_system <> 'SEED'
        """).df()
        quarantine = con.execute("SELECT count(*) FROM silver.quarantine_dead_letter").fetchone()[0]
        coverage_row = records(coverage)[0] if not coverage.empty else {}
        latest = coverage_row.get("latest_date")
        fresh = bool(latest) and (
            datetime.fromisoformat(str(latest)[:10]).date() >= (datetime.now(WIB).date() - timedelta(days=3))
        )
        return {"prices": records(prices), "events": records(events),
                "weather": records(weather) if weather is not None else [],
                "sources": records(sources), "runs": records(runs),
                "coverage": coverage_row,
                # Derived from the warehouse, so a CLI run is reflected too.
                "food_status": "ok" if fresh else "kedaluwarsa",
                "quarantine": quarantine,
                "generated_at": datetime.now(WIB).isoformat()}


def _db_stamp():
    try:
        stat = settings.DB_PATH.stat()
        return (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


def _reload_snapshot():
    global snapshot, snapshot_db_stamp
    stamp = _db_stamp()
    loaded = load_snapshot()
    snapshot = loaded
    snapshot_db_stamp = stamp


def reload_snapshot():
    with snapshot_lock:
        _reload_snapshot()


def ensure_fresh_snapshot():
    """Pick up CLI/manual warehouse writes without waiting for a refresh click."""
    if snapshot is not None and _db_stamp() == snapshot_db_stamp:
        return
    if not snapshot_lock.acquire(blocking=False):
        return
    try:
        if snapshot is not None and _db_stamp() == snapshot_db_stamp:
            return
        _reload_snapshot()
    except Exception:
        log.exception("Warehouse snapshot unavailable")
    finally:
        snapshot_lock.release()


def refresh():
    global last_attempt
    if not refresh_lock.acquire(blocking=False):
        return
    refresh_status.update(running=True, last_error=None)
    last_attempt = datetime.now(WIB)
    summary = {}
    try:
        # pipeline.run owns the warehouse lock only while it reads/writes DuckDB.
        summary = pipeline.run(use_seed=False, use_ai=False)
        reload_snapshot()
        refresh_status["food_status"] = summary.get("food_status")
        refresh_status["food_latest"] = summary.get("food_latest")
        if summary.get("food_status") in ("gagal", "kedaluwarsa"):
            refresh_status["last_error"] = (
                "Cuaca tersimpan, tetapi sumber harga tidak terbarui. "
                "Data harga terakhir tetap ditampilkan."
            )
        else:
            # Only a successful price refresh advances the daily schedule; a failed
            # one must stay due so the 15-minute retry can run.
            refresh_status["last_success"] = datetime.now(WIB).isoformat()
    except Exception:
        log.exception("Daily refresh failed")
        refresh_status["last_error"] = "Pembaruan gagal. Data terakhir tetap tersedia; periksa log server."
    finally:
        refresh_status["running"] = False
        try:
            STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
            temp = STATUS_FILE.with_suffix(".tmp")
            temp.write_text(json.dumps(refresh_status), encoding="utf-8")
            temp.replace(STATUS_FILE)
        except OSError:
            log.exception("Refresh status could not be saved")
        refresh_lock.release()


def due(now=None):
    now = now or datetime.now(WIB)
    last = refresh_status.get("last_success")
    target = now.replace(hour=6, minute=30, second=0, microsecond=0)
    if now < target:
        target -= timedelta(days=1)
    return not last or datetime.fromisoformat(last) < target


def daily_loop():
    while not stop_event.is_set():
        retry_ready = last_attempt is None or datetime.now(WIB) - last_attempt >= timedelta(minutes=15)
        if due() and retry_ready:
            refresh()
        stop_event.wait(60)


@asynccontextmanager
async def lifespan(app):
    global snapshot, snapshot_db_stamp
    stop_event.clear()
    if STATUS_FILE.exists():
        try:
            saved = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
            refresh_status["last_success"] = saved.get("last_success")
        except (ValueError, OSError):
            log.warning("Refresh status unreadable; scheduling a new refresh")
    try:
        reload_snapshot()
    except Exception:
        log.exception("Warehouse snapshot unavailable")
        snapshot = {"prices": [], "events": [], "weather": [], "sources": [], "quarantine": 0}
        snapshot_db_stamp = None
    thread = threading.Thread(target=daily_loop, daemon=True)
    thread.start()
    yield
    stop_event.set()


app = FastAPI(title="NusaPulse", lifespan=lifespan)


@app.middleware("http")
async def local_writes(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin:
            allowed = {"http://localhost:5173", "http://127.0.0.1:5173",
                       "http://localhost:8000", "http://127.0.0.1:8000"}
            parsed = urlsplit(origin)
            loopback = parsed.scheme in ("http", "https") and parsed.hostname in (
                "localhost", "127.0.0.1", "::1"
            )
            if origin not in allowed and parsed.netloc != request.headers.get("host", "") and not loopback:
                return JSONResponse({"detail": "Origin tidak diizinkan."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/dashboard")
def dashboard():
    ensure_fresh_snapshot()
    return {**(snapshot or {}), "refresh": dict(refresh_status),
            "ai_available": bool(settings.GEMINI_API_KEY)}


@app.get("/api/version")
def version():
    """Cheap poll target: the browser downloads the ~6 MB snapshot only when this changes."""
    ensure_fresh_snapshot()
    current = snapshot or {}
    return {"generated_at": current.get("generated_at"),
            "refresh": dict(refresh_status),
            "ai_available": bool(settings.GEMINI_API_KEY)}


@app.get("/api/summary")
def summary():
    """Small public payload for the landing page: counts, latest date, and the top anomalies."""
    ensure_fresh_snapshot()
    current = snapshot or {}
    prices = [
        row for row in (current.get("prices") or []) if row.get("price_source") != "SEED"
    ]
    events = current.get("events") or []
    coverage = current.get("coverage") or {}
    regions = {row["regency_name"] for row in prices}
    commodities = {row["commodity_name"] for row in prices}
    ranked = sorted(
        (row for row in prices if row.get("is_anomaly")),
        key=lambda row: row.get("observation_date") or "",
        reverse=True,
    )[:4]
    return {
        "generated_at": current.get("generated_at"),
        "latest_date": coverage.get("latest_date"),
        "observations": len(prices),
        "regions": len(regions),
        "commodities": len(commodities),
        "anomalies": sum(1 for row in prices if row.get("is_anomaly")),
        "food_status": current.get("food_status"),
        "top": [
            {
                "commodity": row["commodity_name"],
                "region": row["regency_name"],
                "date": row["observation_date"],
                "price": row["price_idr"],
                "unit": row["standard_unit"],
                "wow": row.get("wow_pct"),
                "source": row.get("price_source"),
            }
            for row in ranked
        ],
        "ai_event": next(
            ({"summary": e["summary_explanation_id"], "provider": e["ai_provider"]}
             for e in events if e.get("ai_provider") == "gemini"),
            None,
        ) if prices else None,
    }


@app.post("/api/refresh", status_code=202)
def trigger_refresh():
    if last_attempt and datetime.now(WIB) - last_attempt < timedelta(minutes=5):
        raise HTTPException(429, "Pembaruan baru saja dicoba. Tunggu 5 menit sebelum mencoba lagi.")
    if not refresh_status["running"]:
        threading.Thread(target=refresh, daemon=True).start()
    return {"message": "Pembaruan dijadwalkan. Data terakhir tetap bisa dibaca."}


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


def isolated_query(question):
    """LLM SQL only sees copied gold tables, no files, network, extensions or silver schema."""
    with warehouse_lock, db.connect(read_only=True) as source:
        names = [row[0] for row in source.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='gold'"
        ).fetchall()]
        tables = {name: source.execute(f'SELECT * FROM gold."{name}"').df() for name in names}
        tables["dim_commodity"] = source.execute("SELECT * EXCLUDE(base_price) FROM silver.ref_commodities").df()
    with duckdb.connect(":memory:", config={"enable_external_access": False,
            "memory_limit": "256MB", "threads": 1}) as safe:
        safe.execute("CREATE SCHEMA gold")
        for name, frame in tables.items():
            safe.register("frame", frame)
            safe.execute(f'CREATE TABLE gold."{name}" AS SELECT * FROM frame')
            safe.unregister("frame")
        timer = threading.Timer(15, safe.interrupt)
        # LLM generation precedes execution; start execution timer only after generation.
        ddl = gemini.gold_schema_ddl(safe)
        sql = gemini._generate("Terjemahkan menjadi satu SELECT DuckDB. Hanya skema gold, "
            "tanpa titik koma, tanpa markdown. Gunakan nama komoditas dari dim_commodity.\n"
            + ddl + "\nPertanyaan: " + question, total_timeout=45).strip()
        if sql.startswith("```"):
            sql = sql.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        if not gemini.is_read_only(sql):
            raise ValueError("Query ditolak: hanya satu SELECT yang diizinkan.")
        try:
            timer.start()
            result = safe.execute(f"SELECT * FROM ({sql.rstrip(';')}) q LIMIT 200").df()
        finally:
            timer.cancel()
        return {"sql": sql, "rows": records(result), "columns": list(result.columns)}


ask_lock = threading.Lock()


@app.post("/api/ask")
def ask(body: Question):
    if not settings.GEMINI_API_KEY:
        raise HTTPException(503, "Gemini belum dikonfigurasi di server.")
    if not ask_lock.acquire(blocking=False):
        raise HTTPException(429, "Satu pertanyaan sedang diproses. Coba lagi sebentar.")
    try:
        return isolated_query(body.question)
    except Exception:
        log.exception("Ask Data failed")
        raise HTTPException(422, "Query belum bisa dijalankan. Coba pertanyaan lebih spesifik.")
    finally:
        ask_lock.release()


if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
if (settings.ROOT / "assets").exists():
    app.mount("/photos", StaticFiles(directory=settings.ROOT / "assets"), name="photos")


@app.get("/{path:path}")
def frontend(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404)
    # Two entry points: the landing page at /, the console at /app.
    page = DIST / ("console.html" if path in ("app", "app/", "console.html") else "index.html")
    if path in ("", "index.html", "app", "app/", "console.html"):
        if not page.exists():
            raise HTTPException(404, "Jalankan npm run dev atau npm run build terlebih dahulu.")
        return FileResponse(page)
    # Real files (favicon, robots.txt) are served; an unknown path is a 404,
    # never an HTML page with the wrong content type.
    candidate = (DIST / path).resolve()
    if candidate.is_file() and DIST.resolve() in candidate.parents:
        return FileResponse(candidate)
    raise HTTPException(404)
