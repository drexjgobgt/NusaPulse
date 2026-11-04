"""Google News RSS context for anomaly explanations (FR-05)."""
from __future__ import annotations

import datetime as dt
import xml.etree.ElementTree as ET

import requests

from config import settings


def fetch(
    commodity: str, region: str, days: int = 7, limit: int = 5, until: dt.date | None = None
) -> list[dict]:
    """Headlines published in the `days` window ending on `until` (default: today).

    Anomalies are historical, so the window must follow the observation date;
    otherwise an October event is explained with November headlines.
    """
    end = until or dt.date.today()
    start = end - dt.timedelta(days=days)
    query = f'"{commodity}" "{region}" after:{start} before:{end + dt.timedelta(days=1)}'
    try:
        response = requests.get(
            settings.NEWS_RSS_URL,
            params={"q": query, "hl": "id", "gl": "ID", "ceid": "ID:id"},
            timeout=20,
        )
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except (requests.RequestException, ET.ParseError):
        return []

    items = []
    for item in root.findall(".//item")[:limit]:
        items.append(
            {
                "title": (item.findtext("title") or "").strip(),
                "link": (item.findtext("link") or "").strip(),
                "published": (item.findtext("pubDate") or "").strip(),
            }
        )
    return items
