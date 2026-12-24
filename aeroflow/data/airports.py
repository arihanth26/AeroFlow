"""Airport coordinates and time zones (airportsdata, MIT licensed)."""
from __future__ import annotations

from functools import lru_cache

import airportsdata


@lru_cache
def table() -> dict:
    return airportsdata.load("IATA")


def info(code: str) -> dict | None:
    return table().get(code)
