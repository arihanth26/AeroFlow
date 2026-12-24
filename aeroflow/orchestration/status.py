"""Run status. Each stage owns one file, so jobs running side by side never
overwrite each other. STATUS.json is the aggregate of those files."""
from __future__ import annotations

import os
import subprocess
import time
import traceback
from pathlib import Path

from ..io import read_json, write_json


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def git_rev():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


class Status:
    def __init__(self, run: Path, stages: list[str]):
        self.run_dir, self.names, self.path = run, stages, run / "STATUS.json"
        self._save()

    def file(self, stage):
        return self.run_dir / "stages" / f"{stage}.json"

    def get(self, stage) -> dict:
        f = self.file(stage)
        return read_json(f) if f.exists() else {"state": "pending", "attempts": 0}

    def _save(self, stage=None, record=None):
        if stage:
            write_json(self.file(stage), record)
        st = {k: self.get(k) for k in self.names}
        s = {"run_id": self.run_dir.name, "updated": now(), "git_revision": git_rev(),
             "outputs": str(self.run_dir.resolve()), "stages": st,
             "jobs": sorted({v["job"] for v in st.values() if v.get("job")}),
             "complete": all(v["state"] == "complete" for v in st.values())}
        for lab in ("running", "complete", "pending", "failed"):
            s[f"{lab}_stages"] = [k for k, v in st.items() if v["state"] == lab]
        write_json(self.path, s)
        return s

    def done(self, stage):
        return self.get(stage)["state"] == "complete"

    def run(self, stage, fn, retries=1) -> bool:
        r = self.get(stage)
        for _ in range(retries + 1):
            r.update(state="running", started=now(), attempts=r["attempts"] + 1, job=os.environ.get("SLURM_JOB_ID"))
            r.pop("error", None)
            r.pop("trace", None)
            self._save(stage, r)
            t = time.time()
            try:
                fn()
            except Exception as e:  # noqa: BLE001  every stage must reach a recorded terminal state
                r.update(state="failed", error=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-3000:])
                self._save(stage, r)
                print(r["trace"], flush=True)
                if not isinstance(e, (OSError, RuntimeError)):
                    return False
                continue
            r.update(state="complete", seconds=round(time.time() - t, 1), finished=now())
            self._save(stage, r)
            return True
        return False
