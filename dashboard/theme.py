"""Monochrome console styling and HTML fragments for the NusaPulse dashboard."""
from __future__ import annotations

import html as _html
import math

import streamlit as st

CSS = """
:root {
  --bg: #f4f4f5;
  --surface: #ffffff;
  --ink: #111111;
  --ink-soft: #5f5f5f;
  --hairline: #e6e6e9;
  --fill: #f7f7f8;
  --radius: 18px;
}

html, body, .stApp, [data-testid="stAppViewContainer"] {
  background-color: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}

/* Background: neutral tonal depth + a faint pulse motif, visible only in the gutters.
   Purpose: separates the console surface from the page and carries the product name.
   No hue, no glow, no orbs (see DESIGN.md). */
[data-testid="stAppViewContainer"] {
  background-image:
    linear-gradient(180deg, rgba(255, 255, 255, 0.82) 0%, rgba(255, 255, 255, 0) 46%),
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='600' height='200' viewBox='0 0 600 200'%3E%3Cpath d='M0 100H196l9-17l8 34l9-17h378' fill='none' stroke='%23ebebef' stroke-width='1.5' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat, repeat;
  background-size: 100% 560px, 600px 200px;
}

[data-testid="stHeader"], [data-testid="stDecoration"] { display: none; }
[data-testid="stToolbar"] { display: none; }
footer { display: none; }

/* nav is never permanently hidden:
   desktop locks it open with no collapse control, mobile keeps a visible opener */
@media (min-width: 900px) {
  section[data-testid="stSidebar"] {
    width: 248px !important;
    min-width: 248px !important;
    transform: none !important;
    visibility: visible !important;
  }
  [data-testid="stSidebarCollapseButton"],
  [data-testid="stSidebarCollapsedControl"],
  [data-testid="collapsedControl"],
  [data-testid="stSidebarNavCollapse"] { display: none !important; }
}

@media (max-width: 899px) {
  section[data-testid="stSidebar"] { width: min(320px, 86vw) !important; }
  [data-testid="stSidebarCollapsedControl"],
  [data-testid="collapsedControl"] { display: inline-flex !important; }
  .np-prov { display: none; }
}

.block-container {
  max-width: 1260px;
  padding: 26px 30px 60px;
}

h1, h2, h3 { letter-spacing: -0.022em; color: var(--ink); }

button, [role="button"], a, summary, label[for], select { cursor: pointer; }
button:disabled { cursor: not-allowed; }

button:focus-visible, input:focus-visible, [tabindex]:focus-visible, a:focus-visible {
  outline: 2px solid var(--ink);
  outline-offset: 2px;
}

@media (max-width: 900px) {
  section[data-testid="stSidebar"] > div { padding: 8px 14px 4px; }
  .np-brand { padding: 2px 0 6px; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}

/* sidebar */
section[data-testid="stSidebar"] {
  background: var(--surface);
  border-right: 1px solid var(--hairline);
}
section[data-testid="stSidebar"] > div { padding-top: 14px; }
section[data-testid="stSidebar"] .stButton > button,
section[data-testid="stSidebar"] button[data-testid^="stBaseButton"] {
  width: 100%;
  justify-content: flex-start;
  text-align: left;
  min-height: 44px;
  padding: 10px 14px;
  border-radius: 14px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--ink);
  font-weight: 560;
  box-shadow: none;
}
section[data-testid="stSidebar"] button[data-testid^="stBaseButton"] > div {
  justify-content: flex-start;
  width: 100%;
}
section[data-testid="stSidebar"] button[data-testid^="stBaseButton"] p {
  text-align: left;
  width: 100%;
  margin: 0;
  font-size: 14px;
  color: inherit;
}
section[data-testid="stSidebar"] button[data-testid^="stBaseButton"]:hover {
  background: var(--fill);
  color: var(--ink);
  border-color: var(--hairline);
}
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
  background: var(--ink);
  color: #ffffff;
}
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
  background: #000000;
  color: #ffffff;
}

/* cards: keyed containers get a st-key-card_* class */
[class*="st-key-card_"] {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  padding: 18px 20px 16px;
}
[class*="st-key-card_"] [data-testid="stSelectbox"] { min-width: 104px; }
[class*="st-key-card_movement"] [data-testid="stSelectbox"] { max-width: 132px; }

/* overview split: columns become rows when the container is narrow */
[class*="st-key-split_overview"] [data-testid="stHorizontalBlock"] {
  flex-wrap: wrap;
  gap: 14px;
}
[class*="st-key-split_overview"] [data-testid="stColumn"] {
  flex: 1 1 330px !important;
  width: auto !important;
  min-width: 0 !important;
}
[class*="st-key-split_overview"] [data-testid="stColumn"]:first-child { flex-grow: 2; }

/* main-area controls */
[data-testid="stMain"] button[data-testid^="stBaseButton"] {
  border-radius: 14px;
  min-height: 44px;
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--ink);
  font-weight: 560;
}
[data-testid="stMain"] button[data-testid="stBaseButton-primary"] {
  background: var(--ink);
  color: #ffffff;
  border-color: var(--ink);
}
[data-testid="stMain"] button[data-testid="stBaseButton-primary"]:hover {
  background: #000000;
  color: #ffffff;
}

[data-testid="stTextInput"] input,
[data-testid="stSelectbox"] div[data-baseweb="select"] > div,
[data-testid="stSelectbox"] [data-rac][role="group"],
[data-testid="stSelectbox"] button[role="combobox"],
[data-testid="stSelectbox"] [role="combobox"] {
  border-radius: 14px;
  border: 1px solid var(--hairline) !important;
  background: var(--surface) !important;
  color: var(--ink) !important;
  min-height: 44px;
  font-size: 13px;
}
[data-testid="stTextInput"] input::placeholder { color: #8a8a8a; }

[data-testid="stWidgetLabel"] p {
  color: var(--ink-soft);
  font-size: 12px;
  font-weight: 560;
}

/* typography blocks */
.np-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin: 4px 0 18px;
  flex-wrap: wrap;
}
.np-title { font-size: 26px; font-weight: 680; margin: 0; letter-spacing: -0.03em; }
.np-sub { margin: 4px 0 0; color: var(--ink-soft); font-size: 13px; }
.np-chip {
  display: inline-block;
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--ink);
  border-radius: 999px;
  padding: 7px 14px;
  font-size: 12px;
  font-weight: 560;
  white-space: nowrap;
}
.np-cardhead {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin: 0 0 4px;
}
.np-cardtitle {
  font-size: 15px;
  font-weight: 640;
  margin: 0 !important;
  padding: 0 !important;
  line-height: 1.3;
}
.np-cardmeta { color: var(--ink-soft); font-size: 12px; margin: 0 !important; }
[class*="st-key-card_"] h3,
[class*="st-key-card_"] h3 span { padding: 0 !important; font-size: 15px; }

/* KPI strip: container-based auto-fit, no viewport media queries */
.np-kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(166px, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.np-kpi {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius);
  padding: 18px 18px 16px;
  min-height: 132px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.np-kpi-label { font-size: 12px; color: var(--ink-soft); font-weight: 560; }
.np-kpi-value {
  font-size: 34px;
  font-weight: 680;
  letter-spacing: -0.03em;
  line-height: 1.05;
  font-variant-numeric: tabular-nums;
  margin: 10px 0 6px;
}
.np-kpi-note { font-size: 12px; color: var(--ink-soft); font-variant-numeric: tabular-nums; }
.np-kpi--focus {
  background: var(--ink);
  border-color: var(--ink);
  box-shadow: 0 14px 30px -18px rgba(0, 0, 0, 0.55);
}
.np-kpi--focus .np-kpi-label,
.np-kpi--focus .np-kpi-note { color: #d4d4d4; }
.np-kpi--focus .np-kpi-value { color: #ffffff; }

/* table */
.np-tablewrap { overflow-x: auto; margin: 8px -20px 0; padding: 0 20px; }
.np-table { width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 0; }
.np-table th {
  text-align: left;
  font-size: 11.5px;
  font-weight: 560;
  color: var(--ink-soft);
  padding: 9px 10px;
  border-bottom: 1px solid var(--hairline);
  white-space: nowrap;
}
.np-table td {
  padding: 10px;
  border-bottom: 1px solid var(--hairline);
  vertical-align: middle;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.np-table th:last-child, .np-table td:last-child { padding-right: 4px; text-align: right; }
.np-table tr:last-child td { border-bottom: 0; }
.np-cell-region { display: flex; align-items: center; gap: 10px; }
.np-ava {
  width: 30px; height: 30px;
  border-radius: 9px;
  background: var(--fill);
  border: 1px solid var(--hairline);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 640;
  color: var(--ink);
  flex: 0 0 auto;
}
.np-cell-region small { display: block; color: var(--ink-soft); font-size: 11px; }

.np-pill {
  display: inline-block;
  border-radius: 999px;
  padding: 5px 12px;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
.np-pill--solid { background: var(--ink); color: #ffffff; }
.np-pill--line { background: transparent; color: var(--ink); border: 1px solid #d9d9dd; }

/* notes and states */
.np-note {
  border-radius: 14px;
  padding: 14px 16px;
  font-size: 13px;
  line-height: 1.5;
}
.np-note--quiet { background: var(--fill); border: 1px solid var(--hairline); color: var(--ink); }
.np-note--strong { background: var(--ink); color: #ffffff; }
.np-note b { font-weight: 640; }
[class*="st-key-card_radar"] svg { max-width: 380px; margin: 0 auto; display: block; }
.np-empty { text-align: center; padding: 34px 16px; color: var(--ink-soft); font-size: 13px; }
.np-empty b { display: block; color: var(--ink); font-size: 15px; margin-bottom: 6px; font-weight: 620; }

/* sidebar provenance */
.np-brand { padding: 4px 4px 18px; }
.np-brand-name { font-size: 17px; font-weight: 700; letter-spacing: -0.03em; margin: 0; }
.np-brand-line { font-size: 11px; color: var(--ink-soft); margin: 3px 0 0; }
.np-prov { border: 1px solid var(--hairline); border-radius: 14px; padding: 12px 14px; margin-top: 8px; }
.np-prov-title { font-size: 11px; color: var(--ink-soft); margin: 0 0 8px; font-weight: 560; }
.np-prov-row { display: flex; justify-content: space-between; font-size: 12px; padding: 3px 0; font-variant-numeric: tabular-nums; }
.np-prov-row span:last-child { color: var(--ink-soft); }

@media (max-width: 1100px) {
  .np-kpis { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
}
@media (max-width: 760px) {
  .block-container { padding: 18px 16px 48px; }
  .np-title { font-size: 22px; }
}
"""


def inject() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def html(markup: str) -> None:
    """Render HTML with indentation stripped so Markdown cannot read it as code."""
    st.markdown(" ".join(line.strip() for line in markup.splitlines()), unsafe_allow_html=True)


def esc(value) -> str:
    return _html.escape(str(value if value is not None else ""))


def num(value) -> str:
    try:
        return f"{int(round(float(value))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


def header(title: str, subtitle: str, chip: str) -> None:
    html(
        f"""
        <div class="np-head">
          <div>
            <h1 class="np-title">{esc(title)}</h1>
            <p class="np-sub">{esc(subtitle)}</p>
          </div>
          <span class="np-chip">{esc(chip)}</span>
        </div>
        """
    )


def card_head(title: str, meta: str = "") -> None:
    html(
        f"""
        <div class="np-cardhead">
          <h3 class="np-cardtitle">{esc(title)}</h3>
          <span class="np-cardmeta">{esc(meta)}</span>
        </div>
        """
    )


def kpis(cards: list[dict]) -> None:
    cells = []
    for card in cards:
        focus = " np-kpi--focus" if card.get("focus") else ""
        cells.append(
            f"""
            <div class="np-kpi{focus}">
              <div>
                <div class="np-kpi-label">{esc(card['label'])}</div>
                <div class="np-kpi-value">{esc(card['value'])}</div>
              </div>
              <div class="np-kpi-note">{esc(card['note'])}</div>
            </div>
            """
        )
    html(f'<div class="np-kpis">{"".join(cells)}</div>')


def pill(text: str, solid: bool = False) -> str:
    kind = "np-pill--solid" if solid else "np-pill--line"
    return f'<span class="np-pill {kind}">{esc(text)}</span>'


def initials(name: str) -> str:
    parts = [part for part in str(name).replace("Kab.", "").replace("Kota", "").split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return "".join(part[0] for part in parts[:2]).upper()


def _short_label(label: str) -> str:
    """Radar axes need short names; full kab/kota names collide at 10px."""
    text = str(label).replace("Kab. ", "").replace("Kota ", "").strip()
    return text if len(text) <= 11 else text[:10] + "."


def table(headers: list[str], rows: list[list[str]]) -> None:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    html(
        f"""
        <div class="np-tablewrap">
          <table class="np-table">
            <thead><tr>{head}</tr></thead>
            <tbody>{body}</tbody>
          </table>
        </div>
        """
    )


def region_cell(name: str, parent: str) -> str:
    return (
        f'<div class="np-cell-region"><span class="np-ava">{esc(initials(name))}</span>'
        f"<span>{esc(name)}<small>{esc(parent)}</small></span></div>"
    )


def empty(title: str, body: str) -> None:
    html(f'<div class="np-empty"><b>{esc(title)}</b>{esc(body)}</div>')


def note(title: str, body: str, strong: bool = False) -> None:
    kind = "np-note--strong" if strong else "np-note--quiet"
    html(f'<div class="np-note {kind}"><b>{esc(title)}</b><br>{esc(body)}</div>')


def _point(cx: float, cy: float, radius: float, angle: float) -> tuple[float, float]:
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def radar_svg(
    labels: list[str],
    current: list[float],
    previous: list[float],
    size: int = 360,
) -> str:
    """Hand-built radar: no chart library draws one, and this keeps the palette."""
    if not labels:
        return ""
    labels = [_short_label(label) for label in labels]
    count = len(labels)
    top = max(current + previous + [1])
    cx, cy = size / 2, size / 2
    radius = size * 0.265
    label_radius = radius + size * 0.075
    angles = [-math.pi / 2 + 2 * math.pi * i / count for i in range(count)]

    rings = []
    for level in (0.25, 0.5, 0.75, 1.0):
        points = " ".join(
            f"{x:.1f},{y:.1f}" for x, y in (_point(cx, cy, radius * level, a) for a in angles)
        )
        rings.append(
            f'<polygon points="{points}" fill="none" stroke="#ececef" stroke-width="1"/>'
        )

    spokes = " ".join(
        f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x:.1f}" y2="{y:.1f}" '
        f'stroke="#ececef" stroke-width="1"/>'
        for x, y in (_point(cx, cy, radius, a) for a in angles)
    )

    def polygon(values: list[float], fill: str, stroke: str) -> str:
        points = " ".join(
            f"{x:.1f},{y:.1f}"
            for x, y in (
                _point(cx, cy, radius * (max(v, 0) / top), a) for v, a in zip(values, angles)
            )
        )
        return f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'

    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="#ffffff" stroke="#111111" stroke-width="1.6"/>'
        for x, y in (
            _point(cx, cy, radius * (max(v, 0) / top), a) for v, a in zip(current, angles)
        )
    )

    texts = []
    for label, angle in zip(labels, angles):
        x, y = _point(cx, cy, label_radius, angle)
        x = min(max(x, size * 0.12), size * 0.88)
        anchor = "middle"
        if math.cos(angle) > 0.45:
            anchor = "start"
            x = min(x, size * 0.8)
        elif math.cos(angle) < -0.45:
            anchor = "end"
            x = max(x, size * 0.2)
        texts.append(
            f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="{anchor}" font-size="10" '
            f'fill="#5f5f5f" font-family="inherit">{esc(label)}</text>'
        )

    return (
        f'<svg viewBox="0 0 {size} {size}" width="100%" preserveAspectRatio="xMidYMid meet" '
        f'role="img" '
        f'aria-label="Perbandingan intensitas anomali per wilayah, 30 hari terakhir '
        f'dibanding 30 hari sebelumnya">'
        f"{''.join(rings)}{spokes}"
        f"{polygon(previous, '#e4e4e8', '#c9c9cf')}"
        f"{polygon(current, '#111111', '#111111')}"
        f"{dots}{''.join(texts)}</svg>"
    )


def legend(items: list[tuple[str, str]]) -> None:
    chips = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:7px;'
        f'font-size:12px;color:#5f5f5f;margin-right:16px;font-variant-numeric:tabular-nums;">'
        f'<span style="width:10px;height:10px;border-radius:3px;background:{color};'
        f'border:1px solid rgba(0,0,0,.06);display:inline-block;"></span>{esc(text)}</span>'
        for color, text in items
    )
    html(f'<div style="margin-top:6px;">{chips}</div>')
