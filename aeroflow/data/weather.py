"""NOAA Integrated Surface Database hourly observations, aligned without look-ahead."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import polars as pl

from ..io import store_dir
from . import airports
from .download import DownloadError, fetch

HISTORY = "https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv"
# NCEI redirects its old hourly address to this NOAA Open Data bucket.
HOURLY = "https://noaa-global-hourly-pds.s3.amazonaws.com/{y}/{sid}.csv"
FIELDS = ["wind_ms", "visibility_m", "ceiling_m", "temp_c", "precip_mm"]


def stations(codes: list[str], y0: int, y1: int) -> dict[str, str]:
    h = pl.read_csv(fetch(HISTORY, store_dir() / "raw_noaa" / "isd-history.csv"), infer_schema_length=0)
    h = h.filter((pl.col("BEGIN") <= f"{y0}0101") & (pl.col("END") >= f"{y1}1201")
                 & (pl.col("WBAN") != "99999"))
    by_icao = dict(zip(h["ICAO"], h["USAF"] + h["WBAN"]))
    out = {}
    for c in codes:
        icao = airports.info(c)["icao"]
        if icao in by_icao:
            out[c] = by_icao[icao]
    return out


def parse(path) -> pl.DataFrame:
    with open(path, "rb") as f:
        if b"STATION" not in f.readline():
            raise ValueError(f"{path} is not a station file")
    d = pl.read_csv(path, infer_schema_length=0, ignore_errors=True)
    for c in ("WND", "VIS", "CIG", "TMP", "AA1"):
        if c not in d.columns:
            d = d.with_columns(pl.lit(None, dtype=pl.String).alias(c))

    def part(col, i, missing, scale=1.0):
        v = pl.col(col).str.split(",").list.get(i, null_on_oob=True).cast(pl.Float64, strict=False)
        return pl.when(v.abs() < missing).then(v / scale)

    return d.select(
        time=pl.col("DATE").str.to_datetime("%Y-%m-%dT%H:%M:%S", time_unit="us", strict=False),
        wind_ms=part("WND", 3, 9999, 10), visibility_m=part("VIS", 0, 999999),
        ceiling_m=part("CIG", 0, 99999), temp_c=part("TMP", 0, 9999, 10),
        precip_mm=part("AA1", 1, 9999, 10)).drop_nulls("time").sort("time")


def panel(codes: list[str], times: np.ndarray, years: range) -> tuple[np.ndarray, dict]:
    """[time, airport, field] with the latest observation STRICTLY before each timestamp."""
    ids = stations(codes, years[0], years[-1])
    jobs = [(c, y) for c in ids for y in years]
    errors = {}

    def get(job):
        c, y = job
        try:
            return job, fetch(HOURLY.format(y=y, sid=ids[c]),
                              store_dir() / "raw_noaa" / str(y) / f"{ids[c]}.csv")
        except DownloadError as e:
            errors[f"{c}-{y}"] = str(e)
            return job, None

    with ThreadPoolExecutor(4) as ex:
        files = dict(ex.map(get, jobs))
    out = np.full((len(times), len(codes), len(FIELDS)), np.nan, np.float32)
    grid = pl.DataFrame({"t": times.astype("datetime64[us]")})
    for j, c in enumerate(codes):
        fs = [files.get((c, y)) for y in years]
        fs = [parse(f) for f in fs if f]
        if not fs:
            continue
        obs = pl.concat(fs).sort("time")
        for k, f in enumerate(FIELDS):
            o = obs.select("time", f).drop_nulls()
            if o.height:
                got = grid.join_asof(o, left_on="t", right_on="time", strategy="backward",
                                     tolerance="3h", allow_exact_matches=False)
                out[:, j, k] = got[f].to_numpy()
    cover = float(np.isfinite(out).mean())
    return out, {"stations": ids, "errors": errors, "coverage": cover}
