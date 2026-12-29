"""Pack the unique research records of finished runs into small compressed archives.

Usage: python scripts/pack_archive.py OUT RUNS1 RUNS2 WORK
RUNS1 and RUNS2 hold the reports of the two research phases, WORK the per-event files and stored forecasts.
Nothing is deleted or changed in place. Account names and home paths are replaced, because the archive is public.
Each archive carries SHA256SUMS of its members, and records.json lists every archive.
"""
from __future__ import annotations

import getpass
import hashlib
import io
import json
import lzma
import pickle
import re
import sys
import tarfile
from pathlib import Path

import numpy as np

ME = getpass.getuser()
sha = lambda b: hashlib.sha256(b).hexdigest()
HIDE = [(re.compile(rb"/(?:home|storage|scratch)/[^\s\"':]*?" + ME.encode()), b"$HOME"), (re.compile(ME.encode()), b"USER"),
        (re.compile(rb"\b(?:login-ice|atl1-1)[\w.-]*"), b"NODE")]
SECRET = re.compile(rb"gh[pousr]_[A-Za-z0-9]{20}|github_pat_|-----BEGIN|AKIA[0-9A-Z]{16}|hf_[A-Za-z0-9]{20}|(?i:password|api[_-]?key)\s*[=:]")


def clean(b: bytes) -> bytes:
    for pat, to in HIDE:
        b = pat.sub(to, b)
    if SECRET.search(b):
        raise SystemExit("possible credential found, stopping")
    return b


def pack(out: Path, name: str, files: dict[str, bytes], level=9) -> dict:
    """One reproducible tar.xz: sorted names, no owners and no dates."""
    files = dict(sorted(files.items()))
    files["SHA256SUMS"] = "".join(f"{sha(b)}  {n}\n" for n, b in files.items()).encode()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for n, b in files.items():
            i = tarfile.TarInfo(n)
            i.size, i.mode = len(b), 0o644
            t.addfile(i, io.BytesIO(b))
    z = lzma.compress(raw.getvalue(), preset=level)
    p = out / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(z)
    r = {"path": name, "files": len(files) - 1, "bytes": len(z), "unpacked_bytes": sum(map(len, files.values())), "sha256": sha(z)}
    print(f"{r['bytes']:>10} {r['files']:>6} {r['sha256'][:16]} {name}", flush=True)
    return r


def texts(root: Path, skip=()) -> tuple[dict, int]:
    got, changed = {}, 0
    for f in sorted(root.rglob("*")):
        if f.is_symlink() or not f.is_file() or f.name in skip:
            continue
        b = f.read_bytes()
        c = clean(b)
        changed += b != c
        got[str(f.relative_to(root))] = c
    return got, changed


def arrays(x, at=""):
    """Flatten a pickled forecast into named arrays, which load without running any code."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield from arrays(v, f"{at}/{k}" if at else str(k))
    elif isinstance(x, (list, tuple)) and x and any(isinstance(v, (np.ndarray, dict)) for v in x):
        for k, v in enumerate(x):
            yield from arrays(v, f"{at}/{k}" if at else str(k))
    else:
        a = np.asarray(x)
        if a.dtype == object:
            raise SystemExit(f"unsupported value at {at}")
        yield at or "value", a


def npz(b: bytes) -> bytes:
    d, o = dict(arrays(pickle.loads(b))), io.BytesIO()       # only files this project wrote
    np.savez(o, **d)
    back = np.load(io.BytesIO(o.getvalue()), allow_pickle=False)
    for k, v in d.items():
        if v.dtype != back[k].dtype or v.tobytes() != back[k].tobytes():
            raise SystemExit(f"{k} did not survive conversion")
    return o.getvalue()


def main():
    out, r1, r2, work = map(Path, sys.argv[1:5])
    done, seen = [], 0

    def add(name, files, **k):
        done.append(pack(out, name, files) | k)
    for name, root in (("phase1/reports.tar.xz", r1), ("phase2/reports.tar.xz", r2)):
        f, c = texts(root)
        seen += c
        add(name, f, source=root.name, redacted_files=c)
    f = {}
    for tag, root in (("phase1", r1), ("phase2", r2)):
        base = root.parent.parent
        got, c = texts(base / "logs")
        seen += c
        f |= {f"{tag}/logs/{n}": b for n, b in got.items()}
        f |= {f"{tag}/{x.name}": clean(x.read_bytes()) for x in sorted(base.glob("*.txt")) if x.name != "requirements.txt"}
    f |= {f"sources/{x.name}": clean(x.read_bytes()) for x in sorted((work.parent.parent / "raw_t100").glob("*.json"))}
    add("environment/logs.tar.xz", f, source="logs")
    for d in sorted(x for x in work.iterdir() if x.is_dir()):
        got, c = texts(d)
        seen += c
        home = "phase2" if d.name.startswith("p2_") else "phase1"
        add(f"{home}/{d.name}.tar.xz", got, source=f"runs/full/{d.name}", redacted_files=c)
    P = {x.stem: x for x in work.glob("*.pkl") if x.name.startswith(("cap_", "dur_"))}
    main_ = {k for k in P if "_seed" not in k}
    for name, keys in (("models/forecasts.tar.xz", main_), ("models/forecasts_by_seed.tar.xz", set(P) - main_)):
        add(name, {f"{k}.npz": npz(P[k].read_bytes()) for k in sorted(keys)}, source="runs/full/*.pkl",
            pickles={k: sha(P[k].read_bytes()) for k in sorted(keys)})
    left = sorted(x.name for x in work.iterdir() if x.is_file() and x.stem not in P)
    (out / "records.json").write_text(json.dumps({"archives": done, "redacted_files": seen, "not_packed": left}, indent=1))
    print("total", sum(x["bytes"] for x in done), "bytes,", sum(x["files"] for x in done), "files, not packed:", left)


if __name__ == "__main__":
    main()
