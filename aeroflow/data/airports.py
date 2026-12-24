"""Airport coordinates and time zones (airportsdata, MIT licensed)."""
from __future__ import annotations

from functools import lru_cache

import airportsdata


MISSING = {"PBI": {"name": "Palm Beach International", "iata": "PBI", "icao": "KPBI", "lat": 26.6832,
                   "lon": -80.0956, "tz": "America/New_York"}}


@lru_cache
def table() -> dict:
    # Codes used by BTS in the study window but absent from the current table.
    return {**MISSING, **airportsdata.load("IATA")}


def info(code: str) -> dict | None:
    return table().get(code)
