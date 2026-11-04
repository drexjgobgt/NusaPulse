"""NusaPulse console: overview, prices, weather lead time, AI explanations, Ask Data."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import altair as alt
import pandas as pd
import streamlit as st

try:  # Streamlit Cloud secrets -> env vars before settings reads them
    for _key in (
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "NUSAPULSE_DB",
    ):
        if _key in st.secrets and not os.getenv(_key):
            os.environ[_key] = str(st.secrets[_key])
except Exception:  # no secrets.toml configured
    pass

from dashboard import theme
from src import db, pipeline
from src.transformers import stats_engine

st.set_page_config(page_title="NusaPulse", layout="wide")
theme.inject()

INK = "#111111"
MUTED = "#9a9aa2"
HAIR = "#e6e6e9"
SOFT = "#5f5f5f"
FONT = "Segoe UI, Helvetica, Arial, sans-serif"

VIEWS = ["Overview", "Harga", "Cuaca", "Penjelasan AI", "Tanya Data"]

CATEGORY_LABELS = {
    "CUACA_EKSTREM": "Cuaca ekstrem",
    "GANGGUAN_DISTRIBUSI": "Gangguan distribusi",
    "TREN_MUSIMAN": "Tren musiman",
    "KENAIKAN_BIAYA_PRODUKSI": "Kenaikan biaya produksi",
    "TIDAK_DIKETAHUI": "Belum diketahui",
}


def _latest_observation():
    """Newest price date in silver, or None when the warehouse is unreadable."""
    try:
        probe = db.connect(read_only=True)
        value = probe.execute(
            "SELECT max(observation_date) FROM silver.silver_food_prices"
        ).fetchone()[0]
        probe.close()
        return pd.Timestamp(value) if value is not None else None
    except Exception:
        return None


@st.cache_resource
def get_connection():
    latest = _latest_observation()
    stale = latest is None or (pd.Timestamp.today().normalize() - latest).days >= 1
    if stale:
        with st.spinner("Memperbarui data harian (PIHPS + Open-Meteo)..."):
            pipeline.run(use_seed=False, use_ai=False)
    return db.connect(read_only=True)


def refresh_data() -> None:
    """Daily refresh also runs in a subprocess so the open read-only handle never blocks it."""
    subprocess.run(
        [sys.executable, "-m", "src.pipeline"],
        cwd=str(ROOT),
        check=False,
        timeout=900,
    )
    st.cache_data.clear()
    st.cache_resource.clear()
    st.rerun()


con = get_connection()


@st.cache_data(ttl=3600)
def load_mart() -> pd.DataFrame:
    frame = con.execute(
        """
        SELECT m.*, r.regency_name, r.province_name, c.commodity_name, c.category
        FROM gold.fact_commodity_weather_mart m
        JOIN gold.dim_region r USING (regency_bps_code)
        JOIN silver.ref_commodities c USING (commodity_id)
        ORDER BY m.observation_date
        """
    ).df()
    frame["observation_date"] = pd.to_datetime(frame["observation_date"])
    return frame


@st.cache_data(ttl=3600)
def load_events() -> pd.DataFrame:
    frame = con.execute(
        """
        SELECT e.*, r.regency_name, r.province_name, c.commodity_name
        FROM gold.fact_anomaly_events e
        JOIN gold.dim_region r USING (regency_bps_code)
        JOIN silver.ref_commodities c USING (commodity_id)
        ORDER BY e.observation_date DESC, e.confidence_score DESC
        """
    ).df()
    frame["observation_date"] = pd.to_datetime(frame["observation_date"])
    return frame


@st.cache_data(ttl=3600)
def source_counts() -> list[tuple[str, int]]:
    return con.execute(
        "SELECT coalesce(source_system, 'UNKNOWN'), count(*) FROM silver.silver_food_prices "
        "GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()


@st.cache_data(ttl=3600)
def quarantine_count() -> int:
    return con.execute("SELECT count(*) FROM silver.quarantine_dead_letter").fetchone()[0]


def axis(**kwargs):
    base = dict(
        grid=False,
        domainColor=HAIR,
        tickColor=HAIR,
        labelColor=SOFT,
        labelFontSize=11,
        titleColor=SOFT,
        titleFontSize=11,
        labelFont=FONT,
        titleFont=FONT,
    )
    base.update(kwargs)
    return alt.Axis(**base)


def legend(**kwargs):
    base = dict(
        orient="top",
        title=None,
        labelColor=SOFT,
        labelFontSize=11,
        labelFont=FONT,
        symbolSize=90,
        symbolType="square",
    )
    base.update(kwargs)
    return alt.Legend(**base)


def pct_change(current: float, previous: float) -> str:
    if not previous:
        return "tanpa pembanding"
    delta = (current - previous) / previous * 100
    return f"{delta:+.0f}% vs periode lalu"


def render_sidebar(mart: pd.DataFrame) -> str:
    with st.sidebar:
        theme.html(
            """
            <div class="np-brand">
              <p class="np-brand-name">NusaPulse</p>
              <p class="np-brand-line">Harga x cuaca x anomali</p>
            </div>
            """
        )
        if "view" not in st.session_state:
            st.session_state.view = VIEWS[0]
        with st.container(key="nav_menu"):
            for name in VIEWS:
                active = st.session_state.view == name
                if st.button(
                    name,
                    key=f"nav_{name}",
                    type="primary" if active else "secondary",
                    width="stretch",
                ):
                    st.session_state.view = name
                    st.rerun()

        theme.html('<div style="height:1px;background:#e6e6e9;margin:16px 0 14px;"></div>')

        sources = source_counts()
        last = mart["observation_date"].max() if not mart.empty else None
        rows = "".join(
            f'<div class="np-prov-row"><span>{theme.esc(name)}</span><span>{theme.num(count)}</span></div>'
            for name, count in sources
        )
        theme.html(
            f"""
            <div class="np-prov">
              <p class="np-prov-title">Sumber harga</p>
              {rows or '<div class="np-prov-row"><span>belum ada</span><span>0</span></div>'}
              <div class="np-prov-row"><span>Karantina</span><span>{theme.num(quarantine_count())}</span></div>
              <div class="np-prov-row"><span>Data s.d.</span><span>{last.strftime('%d %b %Y') if last is not None else '-'}</span></div>
            </div>
            """
        )
        if any(name == "SEED" for name, _ in sources):
            theme.html(
                '<div class="np-note np-note--quiet" style="margin-top:10px;font-size:12px;">'
                "Ada baris sintetis (SEED) karena sumber live tidak lengkap.</div>"
            )
        if st.button("Perbarui data", key="refresh_data", width="stretch"):
            refresh_data()
    return st.session_state.view


def overview(mart: pd.DataFrame) -> None:
    latest = mart["observation_date"].max()
    start = latest - pd.Timedelta(days=29)
    before = latest - pd.Timedelta(days=59)

    recent = mart[mart["is_anomaly"] & (mart["observation_date"] >= start)]
    earlier = mart[
        mart["is_anomaly"]
        & (mart["observation_date"] >= before)
        & (mart["observation_date"] < start)
    ]

    theme.header(
        "Overview",
        "Ringkasan harga pangan dan anomali yang perlu ditindaklanjuti.",
        f"Data s.d. {latest.strftime('%d %b %Y')}",
    )

    theme.kpis(
        [
            {
                "label": "Harga terpantau",
                "value": theme.num(len(mart)),
                "note": f"{mart['regency_name'].nunique()} wilayah",
            },
            {
                "label": "Anomali 30 hari",
                "value": theme.num(len(recent)),
                "note": pct_change(len(recent), len(earlier)),
                "focus": True,
            },
            {
                "label": "Wilayah",
                "value": theme.num(mart["regency_name"].nunique()),
                "note": "kabupaten/kota",
            },
            {
                "label": "Komoditas",
                "value": theme.num(mart["commodity_name"].nunique()),
                "note": "pangan strategis",
            },
            {
                "label": "Baris karantina",
                "value": theme.num(quarantine_count()),
                "note": "gagal validasi",
            },
        ]
    )

    with st.container(key="split_overview"):
        left, right = st.columns([2, 1], gap="medium")

        with left:
            with st.container(key="card_movement"):
                theme.card_head("Pergerakan harian", "pasangan wilayah-komoditas")
                window = st.selectbox(
                    "Rentang",
                    [7, 14, 30],
                    index=1,
                    format_func=lambda d: f"{d} hari",
                    label_visibility="collapsed",
                    key="window",
                )

                window_start = latest - pd.Timedelta(days=window - 1)
                slice_ = mart[mart["observation_date"] >= window_start].dropna(subset=["wow_pct"])
                if slice_.empty:
                    theme.empty("Belum ada pergerakan", "Data WoW belum cukup untuk rentang ini.")
                else:
                    up = slice_[slice_["wow_pct"] > 0].groupby("observation_date").size()
                    down = slice_[slice_["wow_pct"] <= 0].groupby("observation_date").size()
                    daily = (
                        pd.DataFrame({"Naik": up, "Turun": down})
                        .fillna(0)
                        .reset_index()
                        .melt("observation_date", var_name="arah", value_name="jumlah")
                    )
                    # Ordinal x, not temporal: xOffset only groups on a discrete scale.
                    daily["tanggal"] = daily["observation_date"].dt.strftime("%d %b")
                    order = list(dict.fromkeys(daily["tanggal"]))
                    chart = (
                        alt.Chart(daily)
                        .mark_bar(size=8, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                        .encode(
                            x=alt.X(
                                "tanggal:O",
                                title=None,
                                sort=order,
                                axis=axis(labelAngle=0),
                            ),
                            xOffset=alt.XOffset("arah:N", sort=["Naik", "Turun"]),
                            y=alt.Y("jumlah:Q", title=None, axis=axis(tickMinStep=1)),
                            color=alt.Color(
                                "arah:N",
                                scale=alt.Scale(domain=["Naik", "Turun"], range=[INK, MUTED]),
                                legend=legend(),
                            ),
                            tooltip=[
                                alt.Tooltip("tanggal:O", title="Tanggal"),
                                alt.Tooltip("arah:N", title="Arah"),
                                alt.Tooltip("jumlah:Q", title="Wilayah-komoditas"),
                            ],
                        )
                        .properties(height=236)
                        .configure_view(strokeWidth=0)
                    )
                    st.altair_chart(chart, width="stretch")
                    theme.legend([(INK, "Harga naik"), (MUTED, "Harga turun")])

        with right:
            with st.container(key="card_radar"):
                theme.card_head("Anomali per wilayah", "30 hari vs sebelumnya")
                current = recent.groupby("regency_name").size()
                previous = earlier.groupby("regency_name").size()
                regions = sorted(mart["regency_name"].unique())
                if not current.any() and not previous.any():
                    theme.empty("Belum ada anomali", "Tidak ada kejadian pada dua periode terakhir.")
                else:
                    theme.html(
                        theme.radar_svg(
                            regions,
                            [float(current.get(r, 0)) for r in regions],
                            [float(previous.get(r, 0)) for r in regions],
                        )
                    )
                    theme.legend([(INK, "30 hari terakhir"), ("#e4e4e8", "30 hari sebelumnya")])

    with st.container(key="card_table"):
        head, search = st.columns([2, 1])
        with head:
            theme.card_head("Anomali terbaru", "diurutkan dari kejadian terakhir")
        with search:
            query = st.text_input(
                "Cari",
                placeholder="Cari wilayah atau komoditas",
                label_visibility="collapsed",
            )

        rows_source = mart[mart["is_anomaly"]].sort_values("observation_date", ascending=False)
        if query:
            needle = query.strip().lower()
            rows_source = rows_source[
                rows_source["regency_name"].str.lower().str.contains(needle, na=False)
                | rows_source["commodity_name"].str.lower().str.contains(needle, na=False)
            ]
        if rows_source.empty:
            theme.empty("Tidak ada hasil", "Coba kata kunci lain atau ubah rentang.")
        else:
            rows = []
            for row in rows_source.head(8).itertuples():
                severity = "Kritis" if (row.z_score or 0) >= 4 else "Waspada"
                rows.append(
                    [
                        theme.region_cell(row.regency_name, row.province_name),
                        theme.esc(row.commodity_name),
                        row.observation_date.strftime("%d %b"),
                        f"Rp {theme.num(row.price_idr)}",
                        f"{(row.wow_pct or 0):+.1f}%",
                        f"{(row.z_score or 0):.1f}",
                        theme.pill(severity, solid=severity == "Kritis"),
                    ]
                )
            theme.table(
                ["Wilayah", "Komoditas", "Tanggal", "Harga", "Delta 7h", "Z", "Status"], rows
            )


def harga(mart: pd.DataFrame) -> None:
    theme.header(
        "Harga",
        "Tren harga eceran per wilayah dan komoditas.",
        f"Data s.d. {mart['observation_date'].max().strftime('%d %b %Y')}",
    )
    left, right = st.columns(2, gap="medium")
    with left:
        commodity = st.selectbox("Komoditas", sorted(mart["commodity_name"].unique()))
    with right:
        region = st.selectbox("Wilayah", sorted(mart["regency_name"].unique()))

    series = mart[
        (mart["commodity_name"] == commodity) & (mart["regency_name"] == region)
    ].sort_values("observation_date")
    if series.empty:
        theme.empty("Data tidak tersedia", "Kombinasi ini belum punya observasi.")
        return

    with st.container(key="card_trend"):
        theme.card_head(f"{commodity} di {region}", f"{len(series)} observasi")
        chart = (
            alt.Chart(series)
            .mark_line(color=INK, strokeWidth=2)
            .encode(
                x=alt.X("observation_date:T", title=None, axis=axis(format="%d %b")),
                y=alt.Y(
                    "price_idr:Q",
                    title=None,
                    scale=alt.Scale(zero=False),
                    axis=axis(format=",.0f"),
                ),
                tooltip=[
                    alt.Tooltip("observation_date:T", title="Tanggal", format="%d %b %Y"),
                    alt.Tooltip("price_idr:Q", title="Harga", format=",.0f"),
                ],
            )
            .properties(height=260)
            .configure_view(strokeWidth=0)
        )
        st.altair_chart(chart, width="stretch")

    with st.container(key="card_snapshot"):
        theme.card_head("Harga terakhir per wilayah", commodity)
        latest_date = mart["observation_date"].max()
        snapshot = mart[
            (mart["commodity_name"] == commodity)
            & (mart["observation_date"] == latest_date)
        ].sort_values("price_idr", ascending=False)
        if snapshot.empty:
            theme.empty("Belum ada harga terbaru", "Coba komoditas lain.")
        else:
            rows = [
                [
                    theme.region_cell(row.regency_name, row.province_name),
                    f"Rp {theme.num(row.price_idr)}",
                    "naik" if (row.wow_pct or 0) > 0 else "turun",
                    f"{(row.wow_pct or 0):+.1f}%",
                ]
                for row in snapshot.itertuples()
            ]
            theme.table(["Wilayah", "Harga", "Arah 7 hari", "Delta 7h"], rows)


def cuaca(mart: pd.DataFrame) -> None:
    theme.header(
        "Cuaca",
        "Curah hujan sebagai pendahulu pergerakan harga.",
        f"Data s.d. {mart['observation_date'].max().strftime('%d %b %Y')}",
    )
    left, right = st.columns(2, gap="medium")
    with left:
        region = st.selectbox("Wilayah", sorted(mart["regency_name"].unique()))
    with right:
        commodity = st.selectbox("Komoditas", sorted(mart["commodity_name"].unique()))

    series = mart[
        (mart["regency_name"] == region) & (mart["commodity_name"] == commodity)
    ].sort_values("observation_date")
    if series.empty or series["rainfall_mm"].isna().all():
        theme.empty("Data belum lengkap", "Wilayah ini belum punya observasi cuaca.")
        return

    with st.container(key="card_weather"):
        theme.card_head(f"Hujan dan harga, {region}", f"{commodity}")
        price = (
            alt.Chart(series)
            .mark_line(color=INK, strokeWidth=2)
            .encode(
                x=alt.X("observation_date:T", title=None, axis=axis(format="%d %b")),
                y=alt.Y(
                    "price_idr:Q",
                    title="Harga (Rp)",
                    scale=alt.Scale(zero=False),
                    axis=axis(format=",.0f"),
                ),
            )
            .properties(height=220)
        )
        rain = (
            alt.Chart(series)
            .mark_bar(color=MUTED, size=5)
            .encode(
                x=alt.X("observation_date:T", title=None, axis=axis(format="%d %b")),
                y=alt.Y("rainfall_mm:Q", title="Hujan (mm)", axis=axis()),
            )
            .properties(height=130)
        )
        st.altair_chart(
            alt.vconcat(price, rain).resolve_scale(y="independent").configure_view(strokeWidth=0),
            width="stretch",
        )

    with st.container(key="card_lag"):
        correlations = stats_engine.lag_correlation(series["rainfall_mm"], series["price_idr"])
        best, value = stats_engine.best_lag(correlations)
        theme.card_head("Korelasi silang", f"lead time terkuat {best} hari")
        corr_frame = pd.DataFrame(
            {"Jeda": [f"{k} hari" for k in correlations], "r": list(correlations.values())}
        )
        chart = (
            alt.Chart(corr_frame)
            .mark_bar(size=44, color=INK, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            .encode(
                x=alt.X("Jeda:O", title=None, axis=axis(labelAngle=0)),
                y=alt.Y("r:Q", title="r", axis=axis(format=".2f")),
                tooltip=[alt.Tooltip("Jeda:O"), alt.Tooltip("r:Q", format=".3f")],
            )
            .properties(height=200)
            .configure_view(strokeWidth=0)
        )
        st.altair_chart(chart, width="stretch")
        theme.note(
            "Cara membaca",
            f"Korelasi tertinggi pada jeda {best} hari (r = {value:.2f}). "
            "Korelasi bukan bukti kausalitas, dan nilai r di bawah 0,3 lemah.",
        )


def penjelasan(events: pd.DataFrame) -> None:
    theme.header(
        "Penjelasan AI",
        "Anomali yang sudah dianalisis beserta rekomendasi tindakan.",
        f"{len(events)} kejadian" if not events.empty else "belum ada kejadian",
    )
    if events.empty:
        theme.empty(
            "Belum ada penjelasan",
            "Jalankan pipeline dengan GEMINI_API_KEY untuk mengisi analisis anomali.",
        )
        return

    for row in events.head(12).itertuples():
        provider = "Gemini" if row.ai_provider == "gemini" else "Aturan fallback"
        confidence = f"{row.confidence_score:.2f}" if row.confidence_score is not None else "-"
        theme.html(
            f"""
            <div class="np-note np-note--quiet" style="margin-bottom:12px;">
              <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:8px;">
                <b>{theme.esc(row.commodity_name)} di {theme.esc(row.regency_name)}</b>
                <span style="color:#5f5f5f;font-size:12px;">
                  {row.observation_date.strftime('%d %b %Y')} · keyakinan {theme.esc(confidence)}
                </span>
              </div>
              <div style="margin-bottom:8px;">{theme.esc(row.summary_explanation_id)}</div>
              <div style="margin-bottom:10px;"><b>Tindakan:</b> {theme.esc(row.recommended_action)}</div>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                {theme.pill(CATEGORY_LABELS.get(str(row.root_cause_category), str(row.root_cause_category)), solid=True)}
                {theme.pill(provider, solid=False)}
              </div>
            </div>
            """
        )


def tanya_data() -> None:
    theme.header(
        "Tanya Data",
        "Hanya tersedia di konsol React dengan sandbox SQL terisolasi.",
        "/app",
    )
    theme.note(
        "Pindah ke konsol",
        "UI Streamlit tidak lagi menjalankan SQL dari model karena tidak memiliki sandbox "
        "yang sama dengan konsol. Buka /app dan pilih Tanya data di sana.",
        strong=True,
    )


try:
    mart = load_mart()
    events = load_events()
except Exception as exc:
    theme.note("Data tidak bisa dibaca", str(exc), strong=True)
    st.stop()

if mart.empty:
    theme.header("Overview", "Belum ada data.", "-")
    theme.empty("Warehouse kosong", "Jalankan python -m src.pipeline lebih dulu.")
    st.stop()

view = render_sidebar(mart)

try:
    if view == "Overview":
        overview(mart)
    elif view == "Harga":
        harga(mart)
    elif view == "Cuaca":
        cuaca(mart)
    elif view == "Penjelasan AI":
        penjelasan(events)
    else:
        tanya_data()
except Exception as exc:  # never show Streamlit's raw traceback in the console UI
    theme.note("Tampilan gagal dimuat", f"{type(exc).__name__}: {exc}", strong=True)
