import argparse
import sys
from pathlib import Path


def main():
    a = argparse.ArgumentParser(prog="aeroflow")
    s = a.add_subparsers(dest="cmd", required=True)
    r = s.add_parser("run", help="run or resume stages; completed stages are skipped")
    r.add_argument("--config", default="configs/full.yaml")
    r.add_argument("--stages", nargs="*")
    r.add_argument("--run-id")
    t = s.add_parser("status")
    t.add_argument("--run-id", default="full")
    v = a.parse_args()
    if v.cmd == "status":
        from .orchestration.pipeline import STAGES
        from .orchestration.status import Status
        p = Path("runs") / v.run_id
        if not p.exists():
            sys.exit(f"no run named {v.run_id}")
        d = Status(p, STAGES)._save()
        for k, x in d["stages"].items():
            print(f"{k:12} {x['state']:9} {x.get('seconds', '')} {x.get('error', '')}")
        print("complete:", d["complete"], "updated:", d["updated"], "jobs:", d["jobs"])
        return
    from .orchestration.pipeline import STAGES, execute
    bad = set(v.stages or []) - set(STAGES)
    if bad:
        a.error(f"unknown stages {sorted(bad)}; choose from {STAGES}")
    sys.exit(0 if execute(v.config, v.stages, v.run_id) else 1)


if __name__ == "__main__":
    main()
