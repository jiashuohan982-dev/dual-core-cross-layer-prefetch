"""Run & evaluate V2 prefetching schemes on the exact 12.24 16-case dual-core benchmark suite."""
import csv
import json
import math
import os
import re
import statistics as st
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

P = Path(__file__).resolve().parent
SYS_SCRIPT = Path("/mnt/e/研究生课程资料/现代SoC芯片架构设计/期末项目/12.24最终项目/system24.py")
ROOT = Path("runs_v2").resolve()
ROOT.mkdir(exist_ok=True)
BINARY = Path("build/RISCV/gem5.opt").resolve()

LOADS = "stream bfs jacobi phase interleave".split()
PAIRS = (
    "stream+stream stream+bfs stream+jacobi bfs+bfs "
    "jacobi+jacobi stream+phase interleave+stream phase+phase"
).split()

WARM = 150000
ROI = 500000

# Preset configurations: env overrides on top of RRIP=1, C24=1
CONFIGS = {
    "C": dict(RRIP=1, BUDGET=0, AWARE=0),
    "D": dict(RRIP=1, BUDGET=2, AWARE=0),
    "E": dict(RRIP=1, BUDGET=0, AWARE=1),
    "S1": dict(RRIP=1, BUDGET=0, AWARE=0, S1=1),
    "S1_v2": dict(RRIP=1, BUDGET=0, AWARE=0, S1=2),
    "S1_E": dict(RRIP=1, BUDGET=0, AWARE=1, S1=1),
    "S1v2_E": dict(RRIP=1, BUDGET=0, AWARE=1, S1=2),
    "S3": dict(RRIP=1, BUDGET=0, AWARE=0, S3=1),
    "S3_E": dict(RRIP=1, BUDGET=0, AWARE=1, S3=1),
    "S3v2_E": dict(RRIP=1, BUDGET=0, AWARE=1, S3=2),
    "S2": dict(RRIP=1, BUDGET=0, AWARE=0, S2=1),
    "S2_v2": dict(RRIP=1, BUDGET=0, AWARE=0, S2=2),
    "S2_E": dict(RRIP=1, BUDGET=0, AWARE=1, S2=1),
    "S2v2_E": dict(RRIP=1, BUDGET=0, AWARE=1, S2=2),
    "S2_S3": dict(RRIP=1, BUDGET=0, AWARE=0, S2=2, S3=1),
    "S2v4_S3v3": dict(RRIP=1, BUDGET=0, AWARE=0, S2=4, S3=3),
    "S1_S2_S3": dict(RRIP=1, BUDGET=0, AWARE=1, S1=2, S2=2, S3=1),
    "S4": dict(RRIP=1, BUDGET=0, AWARE=0, S4=1),
    "S4_v2": dict(RRIP=1, BUDGET=0, AWARE=0, S4=2),
    "S4_E": dict(RRIP=1, BUDGET=0, AWARE=1, S4=1),
    "S5": dict(RRIP=1, BUDGET=0, AWARE=0, S5=1),
    "S5_v2": dict(RRIP=1, BUDGET=0, AWARE=0, S5=2),
    "S5_E": dict(RRIP=1, BUDGET=0, AWARE=1, S5=1),
    "S6": dict(RRIP=1, BUDGET=0, AWARE=0, S6=1),
    "S6_v2": dict(RRIP=1, BUDGET=0, AWARE=0, S6=2),
    "S6_E": dict(RRIP=1, BUDGET=0, AWARE=1, S6=1),
    "BEST_2345": dict(RRIP=1, BUDGET=0, AWARE=0, S2=2, S3=3, S4=2, S5=1),
    "BEST_245": dict(RRIP=1, BUDGET=0, AWARE=0, S2=4, S4=2, S5=1),
    "BEST_ALL": dict(RRIP=1, BUDGET=0, AWARE=0, S2=2, S3=3, S4=2, S5=1, S6=1),
    "BEST_ALL_v2": dict(RRIP=1, BUDGET=0, AWARE=0, S2=2, S3=3, S4=2, S5=1, S6=2),
    "BEST_ALL_S1": dict(RRIP=1, BUDGET=0, AWARE=0, S1=2, S2=2, S3=3, S4=2, S5=1, S6=1),
    "ALL": dict(RRIP=1, BUDGET=0, AWARE=1, S1=2, S2=4, S3=3, S4=2, S5=1, S6=1),
}


def run_one(bw, w, cfg_name, extra_env=None, force=False):
    key = f"{bw}_{w}_{cfg_name}"
    out = ROOT / key
    out.mkdir(exist_ok=True)
    done = out / "ok.json"
    if done.exists() and not force:
        return json.loads(done.read_text())

    env = os.environ.copy()
    env.update(WARM=str(WARM), ROI=str(ROI), BW=bw, C24="1")
    for k, v in CONFIGS[cfg_name].items():
        env[k] = str(v)
    if extra_env:
        for k, v in extra_env.items():
            env[k] = str(v)

    cmd = [str(BINARY), "-d", str(out), str(SYS_SCRIPT), "--policy", "static"] + [
        str(Path("bench24", x)) for x in w.split("+")
    ]
    t0 = time.monotonic()
    with open(out / "run.log", "w") as logf:
        rc = subprocess.run(cmd, env=env, stdout=logf, stderr=subprocess.STDOUT, timeout=300).returncode
    log = (out / "run.log").read_text()
    assert rc == 0 and "WINDOW ROI" in log and "STAT24 " in log, (key, rc, log[-600:])
    stats_txt = (out / "stats.txt").read_text()
    st_map = {
        m[1]: float(m[2])
        for m in re.finditer(r"^(\S+)\s+([-+.0-9eE]+|nan)\s+#", stats_txt, re.M)
    }
    assert st_map["simTicks"] == ROI * 1000, (key, st_map["simTicks"])

    row = dict(bw=bw, load=w, v=cfg_name, wall=round(time.monotonic() - t0, 2))
    for i in range(2):
        pre = "system.cpu" + (str(i) if "+" in w else "") + "."
        for label, suf in [
            ("ipc", "ipc"),
            ("miss", "l2cache.demandMisses::total"),
            ("lat", "l2cache.demandAvgMissLatency::total"),
            ("stall", "l2cache.blockedCycles::no_mshrs"),
            ("pf", "l2cache.prefetcher.pfIssued"),
            ("useful", "l2cache.prefetcher.pfUseful"),
        ]:
            row[label + str(i)] = st_map.get(pre + suf, 0.0) if (i == 0 or "+" in w) else 0.0
        if i == 0 or "+" in w:
            assert row["ipc" + str(i)] > 0, (key, pre)
        vals = re.search("CORE24 " + str(i) + " (.*)", log)[1].split()
        row.update({k + str(i): int(n) for k, n in zip("issued budgetStop localStop used granted".split(), vals)})

    for k, suf in [
        ("read", "mem_ctrl.dram.bytesRead::total"),
        ("bus", "mem_ctrl.dram.busUtil"),
        ("qlen", "mem_ctrl.avgRdQLen"),
        ("qlat", "mem_ctrl.dram.avgQLat"),
        ("repl", "l3.replacements"),
    ]:
        row[k] = st_map.get("system." + suf, 0.0)

    row.update(
        zip(
            "epochs busy pressure marked low merged unused evict revisit cross reserved".split(),
            map(int, re.search("STAT24 (.*)", log)[1].split()),
        )
    )
    m_v2 = re.search("V2STAT (.*)", log)
    if m_v2:
        row.update(zip("bypassed impIssued s5DemFirst s4Extra".split(), map(int, m_v2[1].split())))
    else:
        row.update(bypassed=0, impIssued=0, s5DemFirst=0, s4Extra=0)

    done.write_text(json.dumps(row, indent=2))
    return row


def run_suite(cfg_names, force=False):
    jobs = []
    # Always ensure 10 single-core C baselines exist
    for bw in ["low", "normal"]:
        for w in LOADS:
            jobs.append((bw, w, "C", False))
    for cfg in cfg_names:
        for bw in ["low", "normal"]:
            for pair in PAIRS:
                jobs.append((bw, pair, cfg, force))

    # Deduplicate jobs
    seen = set()
    uniq = []
    for bw, w, c, f in jobs:
        if (bw, w, c) not in seen:
            seen.add((bw, w, c))
            uniq.append((bw, w, c, f))

    t0 = time.monotonic()
    res = {}
    with ThreadPoolExecutor(max_workers=int(os.getenv("JOBS", "12"))) as pool:
        futs = {pool.submit(run_one, bw, w, c, None, f): (bw, w, c) for bw, w, c, f in uniq}
        for fut in as_completed(futs):
            k = futs[fut]
            res[k] = fut.result()
    print(f"Completed {len(uniq)} cases in {time.monotonic()-t0:.1f}s")
    return res


def load_all():
    res = {}
    for p in ROOT.glob("*/ok.json"):
        r = json.loads(p.read_text())
        res[(r["bw"], r["load"], r["v"])] = r
    # Compute derived metrics using single-core C
    for (bw, w, v), r in res.items():
        if "+" in w and (bw, w.split("+")[0], "C") in res and (bw, w.split("+")[1], "C") in res:
            rel = [r["ipc" + str(i)] / res[(bw, a, "C")]["ipc0"] for i, a in enumerate(w.split("+"))]
            r["ws"] = sum(rel)
            r["slow"] = 1.0 / min(rel)
            r["wait_ns"] = (
                (r["lat0"] * r["miss0"] + r["lat1"] * r["miss1"]) / max(1.0, r["miss0"] + r["miss1"]) / 1000.0
            )
        else:
            r["ws"] = r["slow"] = 0.0
            r["wait_ns"] = r["lat0"] / 1000.0
        r["MB"] = r["read"] / 1e6
        r["issued"] = r["issued0"] + r["issued1"]
    return res


def summarize(res, v, base="C", detail=False):
    ab = [(res[(bw, w, v)], res[(bw, w, base)]) for bw in ["low", "normal"] for w in PAIRS]
    def gmean(k):
        return 100.0 * (st.geometric_mean([a[k] / b[k] for a, b in ab]) - 1.0)
    wins = sum(a["ws"] > b["ws"] for a, b in ab)
    best = max(ab, key=lambda z: z[0]["ws"] / z[1]["ws"])
    worst = min(ab, key=lambda z: z[0]["ws"] / z[1]["ws"])
    print(
        f"[{v:8s} vs {base}] WS={gmean('ws'):+6.2f}%  Slow={gmean('slow'):+6.2f}%  "
        f"Wait={gmean('wait_ns'):+6.2f}%  MB={gmean('MB'):+6.2f}%  Wins={wins:2d}/16  "
        f"(Best: {best[0]['bw']} {best[0]['load']} {100*(best[0]['ws']/best[1]['ws']-1):+.2f}%, "
        f"Worst: {worst[0]['bw']} {worst[0]['load']} {100*(worst[0]['ws']/worst[1]['ws']-1):+.2f}%)"
    )
    if detail:
        for a, b in ab:
            print(
                f"   {a['bw']:6s} {a['load']:18s} WS={100*(a['ws']/b['ws']-1):+6.2f}% "
                f"Slow={100*(a['slow']/b['slow']-1):+6.2f}% Wait={100*(a['wait_ns']/b['wait_ns']-1):+6.2f}% "
                f"MB={100*(a['MB']/b['MB']-1):+6.2f}% iss={a['issued']:6d} "
                f"byp={a['bypassed']:5d} imp={a['impIssued']:5d} s4={a['s4Extra']:5d} s5={a['s5DemFirst']:5d}"
            )


if __name__ == "__main__":
    args = sys.argv[1:]
    force = "--force" in args
    detail = "--detail" in args
    cfgs = [a for a in args if not a.startswith("--")]
    if not cfgs:
        cfgs = ["C", "E"]
    run_suite(cfgs, force=force)
    res = load_all()
    for c in cfgs:
        if c != "C":
            summarize(res, c, "C", detail=detail)
            if c != "E" and ("low", PAIRS[0], "E") in res:
                summarize(res, c, "E", detail=False)
