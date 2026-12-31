"""Run and validate independent gem5 configurations, keeping raw output."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import json
from pathlib import Path
import re
import subprocess
import time

p = argparse.ArgumentParser()
p.add_argument("gem5", type=Path)
p.add_argument("--bin", type=Path, required=True)
p.add_argument("--out", type=Path, required=True)
p.add_argument("--workloads", nargs="+", required=True, help="name or name+name")
p.add_argument("--policies", nargs="+", required=True)
p.add_argument("--workers", type=int, default=6)
p.add_argument("--max-ticks", type=int, default=0)
a = p.parse_args()
here = Path(__file__).resolve().parent
binary = a.gem5.resolve()
out = a.out.resolve()
out.mkdir(parents=True, exist_ok=True)


def run(case):
    load, policy = case
    directory = out / f"{load}__{policy}"
    directory.mkdir(exist_ok=True)
    valid = directory / "complete.json"
    inputs = [a.bin.resolve() / item for item in load.split("+")]
    cmd = [str(binary), "-d", str(directory), str(here / "system.py"), "--policy", policy]
    if a.max_ticks:
        cmd.extend(["--max-ticks", str(a.max_ticks)])
    cmd.extend(map(str, inputs))
    fingerprint = {str(f): [f.stat().st_mtime_ns, f.stat().st_size]
                   for f in [binary, here / "system.py", *inputs]}
    identity = {"command": cmd, "inputs": fingerprint}
    if valid.exists() and all(json.loads(valid.read_text()).get(k) == v for k, v in identity.items()):
        if (directory / "stats.txt").is_file() and (directory / "config.ini").is_file():
            return f"SKIP {load}/{policy}"
    valid.unlink(missing_ok=True)
    t = time.monotonic()
    with (directory / "run.log").open("wb") as log:
        result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    log = (directory / "run.log").read_text(errors="replace")
    if result.returncode or not re.search(r"^RUN_END tick=\d+ cause=.+ code=0$", log, re.M):
        return f"FAIL {load}/{policy} ({result.returncode})"
    stats = (directory / "stats.txt").read_text()
    if "End Simulation Statistics" not in stats:
        return f"FAIL {load}/{policy} incomplete stats"
    valid.write_text(json.dumps({**identity, "wall_seconds": round(time.monotonic() - t, 2)}, indent=2))
    return f"OK {load}/{policy} ({time.monotonic() - t:.1f}s)"


cases = list(itertools.product(a.workloads, a.policies))
fail = 0
with ThreadPoolExecutor(max_workers=a.workers) as pool:
    for status in pool.map(run, cases):
        print(status, flush=True)
        fail += status.startswith("FAIL")
raise SystemExit(bool(fail))
