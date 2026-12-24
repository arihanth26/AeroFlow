"""BTS T-100 Domestic Segment (U.S. carriers): monthly passengers and freight by carrier and route.

These are monthly totals. Dividing by departures gives an ESTIMATED average load per flight,
not a manifest: every flight of one carrier on one route in one month gets the same value.
"""
from __future__ import annotations

import hashlib
import http.cookiejar
import io
import re
import time
import urllib.parse
import urllib.request
import zipfile

import polars as pl

from ..io import atomic_bytes, store_dir, write_json

FORM = "https://transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FIM&QO_fu146_anzr="
FIELDS = ["DEPARTURES_PERFORMED", "SEATS", "PASSENGERS", "FREIGHT", "MAIL", "UNIQUE_CARRIER", "ORIGIN", "DEST",
          "YEAR", "MONTH", "CLASS"]
KEY = ["carrier", "origin", "dest", "year", "month"]


def fetch_year(year: int):
    out = store_dir() / "raw_t100" / f"{year}.zip"
    if out.exists():
        return out
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", "AeroFlow research")]
    page = op.open(FORM, timeout=120).read().decode("utf8", "replace")
    form = {k: re.search(rf'id="{k}" value="([^"]*)"', page)[1]
            for k in ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION")}
    form |= {"cboGeography": "All", "cboYear": str(year), "cboPeriod": "All", "chkDownloadZip": "on",
             "btnDownload": "Download", **{f: "on" for f in FIELDS}}
    blob = op.open(FORM, urllib.parse.urlencode(form).encode(), timeout=600).read()
    if blob[:2] != b"PK":
        raise RuntimeError(f"T-100 {year}: the server did not return a zip file")
    atomic_bytes(out, blob)
    write_json(out.with_name(out.name + ".source.json"), {
        "url": FORM, "year": year, "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob),
        "retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    return out


def monthly(years) -> pl.DataFrame:
    parts = []
    for y in years:
        with zipfile.ZipFile(fetch_year(y)) as z:
            # The archive also holds small documentation tables, so take the largest file.
            name = max((i for i in z.infolist() if i.filename.lower().endswith(".csv")), key=lambda i: i.file_size)
            parts.append(pl.read_csv(io.BytesIO(z.read(name)), infer_schema_length=0).select(FIELDS))
    d = pl.concat(parts).with_columns(pl.col(FIELDS[:5]).cast(pl.Float64), pl.col("YEAR", "MONTH").cast(pl.Int32))
    # Class F is scheduled passenger service, the only class comparable with on-time records.
    return d.filter((pl.col("CLASS") == "F") & (pl.col("DEPARTURES_PERFORMED") > 0)).group_by(
        carrier="UNIQUE_CARRIER", origin="ORIGIN", dest="DEST", year="YEAR", month="MONTH").agg(
        deps=pl.col("DEPARTURES_PERFORMED").sum(), seats=pl.col("SEATS").sum(), pax=pl.col("PASSENGERS").sum(),
        freight=pl.col("FREIGHT").sum() + pl.col("MAIL").sum())


def attach(flights: pl.DataFrame, t: pl.DataFrame) -> pl.DataFrame:
    """Add est_pax and est_cargo_lb. Falls back from carrier-route-month to route-month to the overall mean."""
    def rate(g):
        return [(pl.col("pax").sum() / pl.col("deps").sum()).alias(f"pax_{g}"),
                (pl.col("freight").sum() / pl.col("deps").sum()).alias(f"cargo_{g}")]
    t = t.filter(pl.col("pax") > 0)
    a, b = t.group_by(KEY).agg(rate("a")), t.group_by(KEY[1:]).agg(rate("b"))
    m = t.select(rate("m")).row(0)
    x = flights.with_columns(year=pl.col("sched_dep").dt.year(), month=pl.col("sched_dep").dt.month().cast(pl.Int32))
    x = x.join(a, on=KEY, how="left", maintain_order="left").join(b, on=KEY[1:], how="left", maintain_order="left")
    return x.with_columns(
        est_pax=pl.coalesce("pax_a", "pax_b", pl.lit(m[0])), est_cargo_lb=pl.coalesce("cargo_a", "cargo_b", pl.lit(m[1])),
        load_source=pl.when(pl.col("pax_a").is_not_null()).then(pl.lit("carrier route month"))
        .when(pl.col("pax_b").is_not_null()).then(pl.lit("route month")).otherwise(pl.lit("overall mean"))
    ).drop("year", "month", "pax_a", "pax_b", "cargo_a", "cargo_b")
