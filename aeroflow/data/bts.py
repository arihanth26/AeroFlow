"""BTS On-Time Performance: acquisition, validation and UTC normalization.

BTS records cover domestic flights of reporting carriers only. International,
cargo, general aviation and most small-carrier movements are absent, so every
traffic count here is a lower bound on true airport demand.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

from ..io import store_dir, write_json
from . import airports
from .download import fetch

URL = ("https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_"
       "Performance_1987_present_{y}_{m}.zip")

COLS = {
    "FlightDate": pl.String, "Reporting_Airline": pl.String, "Tail_Number": pl.String,
    "Flight_Number_Reporting_Airline": pl.String, "Origin": pl.String, "Dest": pl.String,
    "CRSDepTime": pl.String, "DepDelay": pl.Float32, "TaxiOut": pl.Float32,
    "TaxiIn": pl.Float32, "ArrDelay": pl.Float32, "Cancelled": pl.Float32,
    "CancellationCode": pl.String, "Diverted": pl.Float32, "CRSElapsedTime": pl.Float32,
    "ActualElapsedTime": pl.Float32, "Distance": pl.Float32,
}
KEY = ["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline",
       "Origin", "Dest", "CRSDepTime"]


def months(start, end):
    y, m = start
    while (y, m) <= tuple(end):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def month_parquet(y: int, m: int) -> tuple[Path, dict]:
    """One cleaned month, cached. Raw CSV is never unpacked permanently."""
    out = store_dir() / "flights" / f"{y}_{m:02d}.parquet"
    rep = out.with_suffix(".quality.json")
    if out.exists() and rep.exists():
        from ..io import read_json
        return out, read_json(rep)
    z = fetch(URL.format(y=y, m=m), store_dir() / "raw_bts" / f"{y}_{m:02d}.zip")
    with zipfile.ZipFile(z) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        with zf.open(name) as f:
            raw = pl.read_csv(f.read(), columns=list(COLS), schema_overrides=COLS,
                              infer_schema_length=0, encoding="utf8-lossy")
    df, quality = clean(raw)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    df.write_parquet(tmp, compression="zstd")
    tmp.replace(out)
    write_json(rep, quality)
    return out, quality


def clean(raw: pl.DataFrame) -> tuple[pl.DataFrame, dict]:
    missing = set(COLS) - set(raw.columns)
    if missing:
        raise ValueError(f"BTS schema changed, missing columns: {sorted(missing)}")
    n0 = raw.height
    df = raw.unique(subset=KEY, keep="first", maintain_order=True)
    dup = n0 - df.height
    codes = set(df["Origin"].unique()) | set(df["Dest"].unique())
    tz = {c: airports.info(c)["tz"] for c in codes if c and airports.info(c)}
    unknown = sorted(c for c in codes if c and c not in tz)
    before = df.height
    df = df.filter(pl.col("Origin").is_in(list(tz)) & pl.col("Dest").is_in(list(tz)))
    if before - df.height > .002 * before:
        raise ValueError(f"{before - df.height} of {before} flights use unknown airports {unknown}")
    hh = pl.col("CRSDepTime").str.zfill(4)
    mins = hh.str.slice(0, 2).cast(pl.Int32, strict=False) * 60 + \
        hh.str.slice(2, 2).cast(pl.Int32, strict=False)
    df = df.with_columns(
        tz=pl.col("Origin").replace_strict(tz),
        local=pl.col("FlightDate").str.slice(0, 10).str.to_datetime("%Y-%m-%d", time_unit="us")
        + pl.duration(minutes=mins))
    parts = []
    for (zone,), g in df.group_by(["tz"], maintain_order=True):
        # Ambiguous autumn times take the first occurrence. Nonexistent spring times drop.
        parts.append(g.with_columns(
            sched_dep=pl.col("local").dt.replace_time_zone(
                zone, ambiguous="earliest", non_existent="null")
            .dt.convert_time_zone("UTC").dt.replace_time_zone(None)))
    df = pl.concat(parts)
    bad_time = df.filter(pl.col("sched_dep").is_null() | pl.col("CRSElapsedTime").is_null()
                         | (pl.col("CRSElapsedTime") < 10)).height
    df = df.filter(pl.col("sched_dep").is_not_null() & (pl.col("CRSElapsedTime") >= 10))

    def minutes(c):
        return pl.duration(seconds=(pl.col(c).cast(pl.Float64) * 60).round().cast(pl.Int64))

    cancelled = pl.col("Cancelled").fill_null(0) > 0
    diverted = pl.col("Diverted").fill_null(0) > 0
    df = df.with_columns(cancelled=cancelled, diverted=diverted,
                         sched_arr=pl.col("sched_dep") + minutes("CRSElapsedTime"))
    df = df.with_columns(
        act_dep=pl.when(~cancelled).then(pl.col("sched_dep") + minutes("DepDelay")),
        act_arr=pl.when(~cancelled & ~diverted).then(pl.col("sched_arr") + minutes("ArrDelay")))
    df = df.select(
        carrier="Reporting_Airline", number="Flight_Number_Reporting_Airline",
        tail="Tail_Number", origin="Origin", dest="Dest",
        sched_dep="sched_dep", sched_arr="sched_arr", act_dep="act_dep", act_arr="act_arr",
        dep_delay="DepDelay", arr_delay="ArrDelay", taxi_out="TaxiOut", taxi_in="TaxiIn",
        cancelled="cancelled", cancel_code="CancellationCode", diverted="diverted",
        distance="Distance").sort("sched_dep")
    impossible = df.filter(pl.col("act_arr") <= pl.col("act_dep")).height
    df = df.filter(pl.col("act_arr").is_null() | pl.col("act_dep").is_null()
                   | (pl.col("act_arr") > pl.col("act_dep")))
    quality = {
        "rows_raw": n0, "rows_clean": df.height, "duplicates_removed": dup,
        "unknown_airports": unknown, "invalid_schedule_time": bad_time,
        "arrival_before_departure_removed": impossible,
        "cancelled": int(df["cancelled"].sum()), "diverted": int(df["diverted"].sum()),
        "missing_tail": int(df["tail"].is_null().sum()),
        "flown_missing_dep_delay": df.filter(~pl.col("cancelled") & pl.col("dep_delay").is_null()).height,
        "dep_delay_over_24h": df.filter(pl.col("dep_delay") > 1440).height}
    return df, quality


def load(cfg: dict) -> tuple[pl.DataFrame, list[dict]]:
    paths, quality = [], []
    for y, m in months(cfg["data"]["start"], cfg["data"]["end"]):
        p, q = month_parquet(y, m)
        paths.append(p)
        quality.append({"month": f"{y}-{m:02d}", **q})
    return pl.read_parquet(paths), quality
