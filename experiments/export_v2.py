"""Export all runs_v2 results to results_v2.csv and print the final summary table."""
import csv
import statistics as st
from pathlib import Path
import run_v2

res = run_v2.load_all()
rows = sorted(res.values(), key=lambda r: (r["v"], r["bw"], r["load"]))
out = Path(__file__).resolve().parent / "results_v2.csv"
with out.open("w", newline="", encoding="utf-8-sig") as fp:
    w = csv.DictWriter(fp, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(f"Exported {len(rows)} rows to {out}")

order = [
    "D", "E", "S1", "S1_v2", "S3", "S3v2_E", "S2", "S2_v2",
    "S2_S3", "S1_S2_S3", "S4", "S4_v2", "S5", "S5_v2", "S6", "S6_v2",
    "BEST_245", "BEST_2345", "BEST_ALL_S1", "BEST_ALL_v2", "ALL"
]
print("\n=== FINAL SUMMARY vs BASELINE C (16 dual-core cases, geometric mean) ===")
for c in order:
    if ("low", run_v2.PAIRS[0], c) in res:
        run_v2.summarize(res, c, "C", detail=False)
