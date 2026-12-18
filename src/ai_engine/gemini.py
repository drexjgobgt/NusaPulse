"""Gemini integration: anomaly explainer (FR-05) and Text-to-SQL (FR-06).

No SDK: one REST helper keeps the dependency surface small.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time

import requests

from config import settings

log = logging.getLogger(__name__)

EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {
        "root_cause_category": {
            "type": "string",
            "enum": [
                "CUACA_EKSTREM",
                "GANGGUAN_DISTRIBUSI",
                "TREN_MUSIMAN",
                "KENAIKAN_BIAYA_PRODUKSI",
                "TIDAK_DIKETAHUI",
            ],
        },
        "confidence_score": {"type": "number"},
        "summary_explanation_id": {"type": "string"},
        "recommended_action": {"type": "string"},
    },
    "required": [
        "root_cause_category",
        "confidence_score",
        "summary_explanation_id",
        "recommended_action",
    ],
}

ALLOWED_CATEGORIES = set(EXPLAIN_SCHEMA["properties"]["root_cause_category"]["enum"])

FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|copy|install|load|"
    r"pragma|export|import|call|set|truncate|grant|revoke)\b",
    re.IGNORECASE,
)


def _models() -> list[str]:
    """Configured model first, then known-good fallbacks. Flash aliases get 503 spikes."""
    chain = [settings.GEMINI_MODEL, "gemini-flash-lite-latest", "gemini-3.5-flash"]
    return list(dict.fromkeys(chain))


def _generate(prompt: str, schema: dict | None = None, total_timeout: float = 90) -> str:
    """One deadline for the whole fallback chain, not 90 seconds per attempt."""
    deadline = time.monotonic() + total_timeout
    config = {"temperature": 0.2}
    if schema:
        config["responseMimeType"] = "application/json"
        config["responseSchema"] = schema

    last_error: Exception | None = None
    for model in _models():
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        for attempt in range(2):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                last_error = last_error or TimeoutError("Batas waktu Gemini habis")
                break
            try:
                response = requests.post(
                    url,
                    headers={"x-goog-api-key": settings.GEMINI_API_KEY},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": config},
                    timeout=min(90, max(1, remaining)),
                )
                if response.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(min(1.5, max(0, deadline - time.monotonic())))
                    continue
                response.raise_for_status()
                return response.json()["candidates"][0]["content"]["parts"][0]["text"]
            except requests.HTTPError as exc:
                last_error = exc
                if exc.response is not None and exc.response.status_code == 404:
                    break  # model not available to this key; try the next one
                time.sleep(min(1.0, max(0, deadline - time.monotonic())))
            except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
                last_error = exc
                time.sleep(min(1.0, max(0, deadline - time.monotonic())))
        if deadline <= time.monotonic():
            break
    raise RuntimeError(f"Gemini gagal di semua model: {last_error}")


def fallback_explanation(context: dict, news: list[dict]) -> dict:
    rainfall = context.get("rainfall_14d")
    rain_text = (
        "data hujan 14 hari belum lengkap"
        if rainfall is None
        else f"curah hujan 14 hari {rainfall:.0f} mm"
    )
    return {
        "root_cause_category": "TIDAK_DIKETAHUI",
        "confidence_score": 0.35,
        "summary_explanation_id": (
            f"Harga {context['commodity']} di {context['region']} naik "
            f"{context['wow_pct']:.1f}% WoW dengan {rain_text}. Kenaikan ini belum "
            "dapat dikaitkan secara kausal tanpa data pasokan dan berita terverifikasi."
        ),
        "recommended_action": (
            "Pantau harga 3 hari ke depan dan verifikasi pasokan dari wilayah sentra."
        ),
    }


def explain(context: dict, news: list[dict]) -> tuple[dict, str]:
    """Return (explanation, provider)."""
    if not settings.GEMINI_API_KEY:
        return fallback_explanation(context, news), "rule-based-fallback"

    headlines = "\n".join(f"- {item['title']} ({item['link']})" for item in news) or "-"
    rainfall = context.get("rainfall_14d")
    rain_line = "tidak tersedia" if rainfall is None else f"{rainfall:.0f} mm"
    prompt = (
        "Kamu analis pangan Indonesia. Jelaskan anomali harga berikut secara ringkas, "
        "faktual, dan tanpa spekulasi berlebihan.\n\n"
        f"Komoditas: {context['commodity']}\nWilayah: {context['region']}\n"
        f"Tanggal: {context['observation_date']}\nHarga: Rp {context['price_idr']:.0f}\n"
        f"Perubahan WoW: {context['wow_pct']:.1f}%\n"
        f"Curah hujan 14 hari: {rain_line}\n\n"
        f"Berita pada rentang 7 hari sebelum tanggal tersebut:\n{headlines}\n\n"
        "Bila konteks tidak mendukung penyebab tertentu, pilih TIDAK_DIKETAHUI."
    )
    try:
        raw = _generate(prompt, EXPLAIN_SCHEMA, total_timeout=30)
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Gemini explanation is not an object")
        summary = parsed.get("summary_explanation_id")
        action = parsed.get("recommended_action")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("Gemini explanation is missing summary")
        if not isinstance(action, str) or not action.strip():
            raise ValueError("Gemini explanation is missing recommended_action")
        confidence = float(parsed.get("confidence_score", 0))
        if not math.isfinite(confidence):
            raise ValueError("Gemini confidence is not finite")
        category = str(parsed.get("root_cause_category", "")).strip().upper()
        if category not in ALLOWED_CATEGORIES:
            category = "TIDAK_DIKETAHUI"
        return {
            "root_cause_category": category,
            "confidence_score": confidence,
            "summary_explanation_id": summary.strip(),
            "recommended_action": action.strip(),
        }, "gemini"
    except (requests.RequestException, RuntimeError, ValueError, KeyError, IndexError,
            TypeError, AttributeError) as exc:
        log.warning("Gemini explain fallback: %s", exc)
        return fallback_explanation(context, news), "rule-based-fallback"


def gold_schema_ddl(con) -> str:
    rows = con.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'gold' ORDER BY table_name, ordinal_position"
    ).fetchall()
    tables: dict[str, list[str]] = {}
    for table, column, dtype in rows:
        tables.setdefault(table, []).append(f"  {column} {dtype}")
    return "\n".join(
        f"CREATE TABLE gold.{name} (\n" + ",\n".join(columns) + "\n);"
        for name, columns in tables.items()
    )


def is_read_only(sql: str) -> bool:
    cleaned = sql.strip().rstrip(";").strip()
    return (
        bool(cleaned)
        and cleaned.lower().startswith(("select", "with"))
        and ";" not in cleaned
        and not FORBIDDEN_SQL.search(cleaned)
    )
