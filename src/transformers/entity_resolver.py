"""Map messy source location names onto BPS regency codes (FR-01, NFR-2)."""
from __future__ import annotations

import difflib
import re

import pandas as pd

_PUNCT = re.compile(r"[^a-z0-9\s]")
_SPACES = re.compile(r"\s+")


def normalize(value: str) -> str:
    text = str(value or "").lower().replace("prov.", "provinsi")
    text = _PUNCT.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


class EntityResolver:
    def __init__(self, mapping: dict[str, str]):
        self.mapping = {normalize(k): v for k, v in mapping.items()}
        self.codes = set(self.mapping.values())

    @classmethod
    def from_csv(cls, path) -> "EntityResolver":
        frame = pd.read_csv(path, dtype=str).fillna("")
        return cls(dict(zip(frame["raw_location_string"], frame["regency_bps_code"])))

    def resolve(self, raw_location: str, cutoff: float = 0.86) -> str | None:
        key = normalize(raw_location)
        if not key:
            return None
        if key in self.mapping:
            return self.mapping[key]
        close = difflib.get_close_matches(key, self.mapping.keys(), n=1, cutoff=cutoff)
        return self.mapping[close[0]] if close else None
