"""Collect verified gem5 runs into a reproducible table."""
import csv
import json
from pathlib import Path
import re

folder = Path(__file__).resolve().parent
checks_file = folder / "expected_checksums.txt"
expected = dict(re.findall(r"^(\w+) CHECKSUM (\d+)$", checks_file.read_text(), re.M))
rows = []
for marker in sorted((folder / "results").glob("*/*/complete.json")):
    case = marker.parent
    dataset = case.parent.name
    meta = json.loads(marker.read_text())
    workload, policy = case.name.split("__")
    stats = {}
    for line in (case / "stats.txt").read_text().splitlines():
        fields = line.split()
        if len(fields) > 1:
            try:
                stats[fields[0]] = float(fields[1])
            except ValueError:
                pass
    log = (case / "run.log").read_text(errors="replace")
    config = (case / "config.ini").read_text()
    single = "+" not in workload
    prefix = "system.cpu" if single else "system.cpu0"
    l2 = prefix + ".l2cache"
    pf = l2 + ".prefetcher"
    checks = re.findall(r"CHECKSUM (\d+)", log)
    if single and workload in expected and checks != [expected[workload]]:
        raise SystemExit(f"Wrong checksum for {case}: {checks}")
    verified = (bool(checks) or "Solution Validates" in log
                or bool(re.search(r"Verification\s*=\s*SUCCESSFUL", log)))
    if single and workload != "em_ud_x16" and not verified:
        continue
    if single and policy != "none":
        sections = dict(re.findall(r"^\[([^\]]+)\]\n([^\[]*)", config, re.M))
        prefetch = "system.cpu.l2cache.prefetcher"
        engines = ([f"{prefetch}.prefetchers{i}" for i in range(3)]
                   if policy == "multi" else [prefetch])
        if any("prefetch_on_pf_hit=false" not in sections.get(engine, "")
               for engine in engines):
            continue
    row = dict(dataset=dataset, workload=workload, policy=policy,
               sim_ms=stats["simTicks"] / 1e9, ipc=stats.get(prefix + ".ipc"),
               cpu1_ipc=stats.get("system.cpu1.ipc"),
               demand_misses=stats.get(l2 + ".demandMisses::total"),
               dram_read_bytes=stats.get("system.mem_ctrl.dram.bytesRead::total"),
               dram_write_bytes=stats.get("system.mem_ctrl.dram.bytesWritten::total"),
               queue_issued=stats.get(pf + ".pfIssued"),
               useful=stats.get(pf + ".pfUseful"),
               merged=stats.get(pf + ".merged"),
               bop_fill=stats.get(pf + ".bopFills"),
               cross_pc=stats.get(pf + ".crossPcMatches"),
               changes=stats.get(pf + ".changes"),
               checksum=",".join(checks), wall_seconds=meta["wall_seconds"])
    for engine in ("tagged", "stride", "bop"):
        for metric in ("trained", "generated", "matched", "unique", "selected", "issued"):
            row[engine + "_" + metric] = stats.get(f"{pf}.{metric}::{engine}")
    rows.append(row)
if not rows:
    raise SystemExit("No verified rows")
for name in {r["workload"] for r in rows}:
    observed = {r["checksum"] for r in rows if r["workload"] == name and r["checksum"]}
    if "+" not in name and len(observed) > 1:
        raise SystemExit(f"Result disagreement for {name}: {observed}")
with (folder / "results.csv").open("w", encoding="utf-8-sig", newline="") as output:
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print(f"Validated {len(rows)} rows")
