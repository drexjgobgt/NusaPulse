"""Bronze layer: one raw extract per run, as compressed parquet.

shortcut: holds the parsed extract, not the verbatim HTTP body; archive the
response text separately if source-change forensics are required.
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd

from config import settings


def archive(source: str, frame: pd.DataFrame) -> str | None:
    if frame.empty:
        return None
    target = settings.BRONZE_DIR / source
    target.mkdir(parents=True, exist_ok=True)
    stamped = frame.copy()
    if "observation_date" in stamped:
        stamped["observation_date"] = pd.to_datetime(
            stamped["observation_date"], errors="coerce"
        ).dt.date
    stamped["source_name"] = source
    stamped["extracted_at"] = pd.Timestamp.utcnow()
    stamped["payload_hash"] = stamped.apply(
        lambda row: hashlib.sha256(
            json.dumps(row.to_dict(), default=str, sort_keys=True).encode()
        ).hexdigest(),
        axis=1,
    )
    # One file per run: same-day refreshes must not overwrite each other's raw snapshot.
    path = target / f"{pd.Timestamp.utcnow().strftime('%Y%m%dT%H%M%S')}.parquet"
    stamped.to_parquet(path, index=False)
    return str(path)
