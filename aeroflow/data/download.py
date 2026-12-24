"""Resumable downloads with a provenance manifest."""
from __future__ import annotations

import hashlib
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from ..io import read_json, write_json


class DownloadError(RuntimeError):
    pass


def fetch(url: str, dest: Path, retries: int = 4, timeout: int = 90) -> Path:
    """Download url to dest, resuming a partial file, and record size and SHA-256."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return dest
    part = dest.with_name(dest.name + ".part")
    last: Exception | None = None
    for attempt in range(retries):
        have = part.stat().st_size if part.exists() else 0
        req = urllib.request.Request(url, headers={"User-Agent": "AeroFlow research"})
        if have:
            req.add_header("Range", f"bytes={have}-")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resumed = r.status == 206
                expected = r.headers.get("Content-Length")
                got = 0
                with open(part, "ab" if resumed else "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        got += len(chunk)
                if expected and got != int(expected):
                    raise DownloadError(f"short read for {url}: {got} of {expected}")
            os.replace(part, dest)
            _record(dest, url)
            return dest
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 416:          # stale partial file
                part.unlink(missing_ok=True)
            elif e.code in (401, 403, 404):
                break
        except (OSError, DownloadError) as e:
            last = e
        time.sleep(min(30, 2 ** attempt))
    raise DownloadError(f"could not download {url}: {last}")


def _record(dest: Path, url: str) -> None:
    h = hashlib.sha256()
    with open(dest, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    write_json(dest.with_name(dest.name + ".source.json"), {
        "url": url, "sha256": h.hexdigest(), "bytes": dest.stat().st_size,
        "retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


def manifest(folder: Path) -> list[dict]:
    return [{"file": p.name.removesuffix(".source.json"), **read_json(p)}
            for p in sorted(folder.rglob("*.source.json"))]
