"""Generate 5 publication-grade figures from results_v2.csv for the comprehensive architecture report."""
import csv
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent
FIG_DIR = BASE / "figures"
FIG_DIR.mkdir(exist_ok=True)

# Clean typography with Chinese font support
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 300
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["axes.edgecolor"] = "#CCCCCC"
plt.rcParams["axes.linewidth"] = 0.8

PAIRS = [
    "stream+stream", "stream+bfs", "stream+jacobi", "bfs+bfs",
    "jacobi+jacobi", "stream+phase", "interleave+stream", "phase+phase",
]
PAIR_LABELS = [
    "stream+\nstream", "stream+\nbfs", "stream+\njacobi", "bfs+\nbfs",
    "jacobi+\njacobi", "stream+\nphase", "interleave+\nstream", "phase+\nphase",
]

with (BASE / "results_v2.csv").open(encoding="utf-8-sig") as fp:
    rows = list(csv.DictReader(fp))

R = {(r["bw"], r["load"], r["v"]): {k: (float(v) if k not in ("bw", "load", "v") else v) for k, v in r.items()} for r in rows}

def gmean_vs_c(cfg, key):
    ratios = [R[(bw, w, cfg)][key] / R[(bw, w, "C")][key] for bw in ("low", "normal") for w in PAIRS]
    return 100.0 * (st.geometric_mean(ratios) - 1.0)

def case_vs_c(bw, w, cfg, key):
    return 100.0 * (R[(bw, w, cfg)][key] / R[(bw, w, "C")][key] - 1.0)

# Color palette (clean, colorblind-friendly engineering palette)
C_RED = "#D9534F"
C_GRAY = "#6C7A89"
C_BLUE = "#2B7BBA"
C_TEAL = "#1B9E77"
C_ORANGE = "#E67E22"
C_DARK = "#1B3B6F"
C_PURPLE = "#6C5CE7"

# ---------------------------------------------------------
# Fig 1: Overall Evolution Comparison (WS & Demand Latency)
# ---------------------------------------------------------
def make_fig1():
    items = [
        ("D", "传统固定硬预算对照 (D)", C_RED),
        ("S1", "改进一：拥堵分层预算 (S1)", "#E07A5F"),
        ("S1_v2", "改进一：纯 MSHR 保护 (S1_v2)", "#E07A5F"),
        ("S6_v2", "改进六：L1D 间接预取 (S6_v2)", C_BLUE),
        ("S5", "改进五：DDR3 需求优先 (S5)", C_BLUE),
        ("E", "L3 低优先级插入对照 (E)", C_GRAY),
        ("S2_v2", "改进二：L3 流式旁路 (S2_v2)", C_BLUE),
        ("S3", "改进三：引擎休眠与快恢复 (S3)", C_BLUE),
        ("S2_S3", "组合：改进二 + 三 (S2_S3)", C_TEAL),
        ("S4_v2", "改进四：迟到率动态调距 (S4_v2)", C_BLUE),
        ("BEST_ALL_S1", "最终联合 + MSHR 保护 (BEST_ALL_S1)", C_DARK),
        ("BEST_ALL_v2", "最终联合方案 (BEST_ALL_v2)", C_TEAL),
    ]
    labels = [x[1] for x in items]
    ws_vals = [gmean_vs_c(x[0], "ws") for x in items]
    wait_vals = [gmean_vs_c(x[0], "wait_ns") for x in items]
    colors = [x[2] for x in items]
    y = np.arange(len(items))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 6.2), sharey=True, gridspec_kw={"width_ratios": [1.15, 1.0]})

    bars1 = ax1.barh(y, ws_vals, color=colors, height=0.66, alpha=0.92, edgecolor="none")
    ax1.axvline(0, color="#333333", linewidth=0.9)
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.set_axisbelow(True)
    ax1.set_title("加权吞吐变化相对基线 C（越高越好）", fontsize=11.5, fontweight="bold", pad=10)
    ax1.set_xlabel("几何平均变化 (%)", fontsize=10)
    ax1.set_xlim(-11.0, 18.8)
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=9.5)
    for bar, val in zip(bars1, ws_vals):
        xpos = val + 0.35 if val >= 0 else val - 0.35
        ha = "left" if val >= 0 else "right"
        ax1.text(xpos, bar.get_y() + bar.get_height() / 2, f"{val:+.2f}%",
                 va="center", ha=ha, fontsize=8.8, fontweight="bold" if abs(val) >= 4.5 else "normal",
                 color="#1A1A1A")

    wait_colors = [C_TEAL if v < -3.0 else (C_BLUE if v <= 0 else C_RED) for v in wait_vals]
    bars2 = ax2.barh(y, wait_vals, color=wait_colors, height=0.66, alpha=0.88, edgecolor="none")
    ax2.axvline(0, color="#333333", linewidth=0.9)
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.set_axisbelow(True)
    ax2.set_title("L2 需求缺失平均延迟变化（越低越好）", fontsize=11.5, fontweight="bold", pad=10)
    ax2.set_xlabel("几何平均变化 (%)", fontsize=10)
    ax2.set_xlim(-20.5, 9.0)
    for bar, val in zip(bars2, wait_vals):
        xpos = val + 0.35 if val >= 0 else val - 0.35
        ha = "left" if val >= 0 else "right"
        ax2.text(xpos, bar.get_y() + bar.get_height() / 2, f"{val:+.2f}%",
                 va="center", ha=ha, fontsize=8.8, fontweight="bold" if val <= -9.0 else "normal",
                 color="#1A1A1A")

    for ax in (ax1, ax2):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle("图 1  各架构改进与最终联合方案总体性能对比（16 组双核几何平均）", fontsize=13, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "fig1_evolution_overview.png")
    plt.close(fig)

# ---------------------------------------------------------
# Fig 2: Per-Workload Detailed Comparison (Low & Normal BW)
# ---------------------------------------------------------
def make_fig2():
    cfgs = [
        ("E", "L3 插入对照 (E)", "#8FAADC"),
        ("S3", "改进三：引擎休眠与快恢复 (S3)", C_ORANGE),
        ("S4_v2", "改进四：迟到率动态调距 (S4_v2)", C_BLUE),
        ("BEST_ALL_v2", "最终联合方案 (BEST_ALL_v2)", C_TEAL),
    ]
    fig, axes = plt.subplots(2, 1, figsize=(13.2, 7.6), sharex=True)
    x = np.arange(len(PAIRS))
    w = 0.20

    for ax, (bw, title) in zip(axes, [("low", "低带宽档（tBURST = 7.5 ns）"), ("normal", "正常带宽档（tBURST = 5.0 ns）")]):
        for idx, (cfg, lbl, col) in enumerate(cfgs):
            vals = [case_vs_c(bw, p, cfg, "ws") for p in PAIRS]
            bars = ax.bar(x + (idx - 1.5) * w, vals, width=w, label=lbl, color=col, alpha=0.93)
            # Annotate BEST_ALL_v2 and notable E regressions
            for bar, val in zip(bars, vals):
                if cfg == "BEST_ALL_v2" and abs(val) >= 1.5:
                    va = "bottom" if val >= 0 else "top"
                    dy = 0.8 if val >= 0 else -0.8
                    ax.text(bar.get_x() + bar.get_width() / 2, val + dy, f"{val:+.1f}%",
                            ha="center", va=va, fontsize=7.8, fontweight="bold", color="#0B5345")
                elif cfg == "E" and val <= -4.5:
                    ax.text(bar.get_x() + bar.get_width() / 2, val - 0.9, f"{val:+.1f}%",
                            ha="center", va="top", fontsize=7.5, color="#B03A2E")
        ax.axhline(0, color="#333333", linewidth=0.9)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.set_axisbelow(True)
        ax.set_title(title, fontsize=11, fontweight="bold", loc="left", pad=6)
        ax.set_ylabel("加权吞吐变化 (%)", fontsize=9.8)
        ax.set_ylim(-14, 53 if bw == "normal" else 44)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    axes[0].legend(loc="upper center", bbox_to_anchor=(0.5, 1.21), ncol=4,
                   frameon=True, facecolor="white", edgecolor="#DDDDDD", fontsize=9)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(PAIR_LABELS, fontsize=9.5)
    fig.suptitle("图 2  16 组双核负载分带宽加权吞吐明细对比（相对基线 C）", fontsize=13, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(FIG_DIR / "fig2_per_workload_comparison.png")
    plt.close(fig)

# ---------------------------------------------------------
# Fig 3: Performance vs Bandwidth vs Fairness Trade-off
# ---------------------------------------------------------
def make_fig3():
    pts = [
        ("D", "硬预算 D", (-2.0, -2.5)),
        ("E", "插入对照 E", (-1.2, 1.4)),
        ("S1", "S1", (-2.6, -2.1)),
        ("S1_v2", "S1_v2", (-0.5, -2.5)),
        ("S2_v2", "S2_v2", (0.8, -0.3)),
        ("S3", "S3", (-2.2, -2.5)),
        ("S3v2_E", "S3+E", (-3.5, 0.7)),
        ("S2_S3", "S2+S3", (-2.0, 1.1)),
        ("S4_v2", "S4_v2", (0.9, 0.4)),
        ("S5", "S5", (0.7, -1.6)),
        ("S6_v2", "S6_v2", (-3.0, 1.4)),
        ("BEST_245", "BEST_245", (-2.3, 1.1)),
        ("BEST_ALL_S1", "BEST_ALL_S1", (-5.5, -1.3)),
        ("BEST_ALL_v2", "BEST_ALL_v2", (0.9, 0.3)),
    ]
    xs = [gmean_vs_c(p[0], "MB") for p in pts]
    ys = [gmean_vs_c(p[0], "ws") for p in pts]
    slows = [gmean_vs_c(p[0], "slow") for p in pts]

    fig, ax = plt.subplots(figsize=(10.2, 6.2))
    # Highlight ideal quadrant: WS > 0 and MB <= 0
    ax.axvspan(-19, 0, ymin=(0 - (-10)) / (18 - (-10)), ymax=1.0, color="#E8F8F5", alpha=0.65, zorder=0)
    ax.text(-18.2, 16.4, "理想区域：吞吐提升且 DRAM 读取减少", fontsize=9.8, fontweight="bold", color="#117864")

    sc = ax.scatter(xs, ys, c=slows, cmap="RdYlGn_r", vmin=-10, vmax=14,
                    s=[190 if p[0].startswith("BEST_ALL") else 110 for p in pts],
                    edgecolors="#222222", linewidths=0.9, zorder=3)
    cbar = fig.colorbar(sc, ax=ax, pad=0.02)
    cbar.set_label("最大减速比变化 %（越负越公平）", fontsize=9.5)

    for (cfg, lbl, (dx, dy)), x0, y0, sl in zip(pts, xs, ys, slows):
        fw = "bold" if cfg in ("BEST_ALL_v2", "BEST_ALL_S1", "S4_v2", "S3", "D", "E") else "normal"
        extra = f"\n({y0:+.2f}%, 减速{sl:+.1f}%)" if cfg in ("BEST_ALL_v2", "D", "E", "S4_v2", "S3") else ""
        ax.annotate(lbl + extra, (x0, y0), xytext=(x0 + dx, y0 + dy),
                    fontsize=8.6, fontweight=fw, color="#1A1A1A", zorder=4)

    ax.axhline(0, color="#444444", linewidth=0.9, linestyle="--")
    ax.axvline(0, color="#444444", linewidth=0.9, linestyle="--")
    ax.grid(True, linestyle=":", alpha=0.4)
    ax.set_xlim(-19.0, 14.5)
    ax.set_ylim(-10.0, 18.0)
    ax.set_xlabel("DRAM 读取字节量变化相对基线 C（%）", fontsize=10.5)
    ax.set_ylabel("加权吞吐变化相对基线 C（%）", fontsize=10.5)
    ax.set_title("图 3  吞吐收益、DRAM 读取量与核间公平性三维权衡分布", fontsize=12.5, fontweight="bold", pad=10)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig3_perf_bw_fairness.png")
    plt.close(fig)

# ---------------------------------------------------------
# Fig 4: Key Mechanism Ablations (S1, S5, S6)
# ---------------------------------------------------------
def make_fig4():
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(14.0, 4.7))

    # Subplot A: S1 rescue vs D
    s1_cfgs = ["D", "S1", "S1_v2"]
    s1_lbls = ["硬预算 D\n(固定周期上限)", "改进一 S1\n(拥堵分层)", "改进一 S1_v2\n(纯 MSHR 保护)"]
    x1 = np.arange(3)
    w = 0.34
    ws1 = [gmean_vs_c(c, "ws") for c in s1_cfgs]
    wt1 = [gmean_vs_c(c, "wait_ns") for c in s1_cfgs]
    b1 = ax1.bar(x1 - w / 2, ws1, w, label="加权吞吐变化", color=C_BLUE)
    b2 = ax1.bar(x1 + w / 2, wt1, w, label="需求缺失延迟变化", color=C_ORANGE)
    ax1.axhline(0, color="#333333", linewidth=0.8)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.set_xticks(x1)
    ax1.set_xticklabels(s1_lbls, fontsize=8.8)
    ax1.set_ylabel("相对基线 C 变化 (%)", fontsize=9.5)
    ax1.set_title("(a) 改进一：取消硬预算对性能的修复", fontsize=10.2, fontweight="bold")
    ax1.set_ylim(-9.5, 7.2)
    ax1.legend(fontsize=8.2, loc="lower right")
    for bars in (b1, b2):
        for bar in bars:
            v = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, v + (0.28 if v >= 0 else -0.35),
                     f"{v:+.2f}%", ha="center", va="bottom" if v >= 0 else "top", fontsize=8)

    # Subplot B: S5 vs S5_v2 (Row-buffer piggyback ablation)
    s5_cfgs = ["S5", "S5_v2"]
    s5_lbls = ["改进五 S5\n(允许同页顺带读)", "反照组 S5_v2\n(禁止同页顺带读)"]
    x2 = np.arange(2)
    ws5 = [gmean_vs_c(c, "ws") for c in s5_cfgs]
    wt5 = [gmean_vs_c(c, "wait_ns") for c in s5_cfgs]
    b3 = ax2.bar(x2 - w / 2, ws5, w, label="加权吞吐变化", color=C_TEAL)
    b4 = ax2.bar(x2 + w / 2, wt5, w, label="需求缺失延迟变化", color=C_RED)
    ax2.axhline(0, color="#333333", linewidth=0.8)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(s5_lbls, fontsize=9)
    ax2.set_title("(b) 改进五：DDR3 同页顺带读必要性消融", fontsize=10.2, fontweight="bold")
    ax2.set_ylim(-29.0, 19.0)
    ax2.legend(fontsize=8.2, loc="lower left")
    for bars in (b3, b4):
        for bar in bars:
            v = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, v + (0.7 if v >= 0 else -0.9),
                     f"{v:+.2f}%", ha="center", va="bottom" if v >= 0 else "top", fontsize=8.2, fontweight="bold")

    # Subplot C: S6 on all 4 BFS cases (and 0.00% on 12 non-BFS)
    bfs_cases = [
        ("low", "stream+bfs", "低带宽\nstream+bfs"),
        ("normal", "stream+bfs", "正常带宽\nstream+bfs"),
        ("low", "bfs+bfs", "低带宽\nbfs+bfs"),
        ("normal", "bfs+bfs", "正常带宽\nbfs+bfs"),
    ]
    x3 = np.arange(4)
    v6_1 = [case_vs_c(bw, ld, "S6", "ws") for bw, ld, _ in bfs_cases]
    v6_2 = [case_vs_c(bw, ld, "S6_v2", "ws") for bw, ld, _ in bfs_cases]
    b5 = ax3.bar(x3 - w / 2, v6_1, w, label="S6 (每行预取 8 项)", color="#7FB3D5")
    b6 = ax3.bar(x3 + w / 2, v6_2, w, label="S6_v2 (每行预取 15 项)", color=C_DARK)
    ax3.axhline(0, color="#333333", linewidth=0.8)
    ax3.grid(axis="y", linestyle="--", alpha=0.35)
    ax3.set_xticks(x3)
    ax3.set_xticklabels([c[2] for c in bfs_cases], fontsize=8.3)
    ax3.set_title("(c) 改进六：IMP 在 4 组含 bfs 负载上的收益", fontsize=10.2, fontweight="bold")
    ax3.set_ylim(0, 2.35)
    ax3.legend(fontsize=8.0, loc="upper right", frameon=True, facecolor="white")
    ax3.set_xlabel("注：其余 12 组非 bfs 负载严格零触发 (+0.00%)", fontsize=8.0, color="#444444", labelpad=6)
    for bars in (b5, b6):
        for bar in bars:
            v = bar.get_height()
            ax3.text(bar.get_x() + bar.get_width() / 2, v + 0.05,
                     f"+{v:.2f}%", ha="center", va="bottom", fontsize=7.6)

    for ax in (ax1, ax2, ax3):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_axisbelow(True)

    fig.suptitle("图 4  三项关键专项消融验证：预算修复、DDR3 顺带读与间接访存预取", fontsize=12.5, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / "fig4_key_ablations.png")
    plt.close(fig)

# ---------------------------------------------------------
# Fig 5: Incremental Stacking Progression
# ---------------------------------------------------------
def make_fig5():
    steps = [
        ("C", "双核基线 C\n(SRRIP 三路)"),
        ("E", "L3 插入对照 E\n(低优先级插入)"),
        ("S2_v2", "改进二\n(L3 流式旁路)"),
        ("S2_S3", "+ 改进三\n(休眠+快恢复)"),
        ("BEST_245", "改进二+四+五\n(无引擎休眠)"),
        ("BEST_2345", "+ 改进四、五\n(调距+DRAM 优先)"),
        ("BEST_ALL_v2", "+ 改进六\n(最终联合方案)"),
    ]
    x = np.arange(len(steps))
    ws_vals = [0.0 if c == "C" else gmean_vs_c(c, "ws") for c, _ in steps]
    slow_vals = [0.0 if c == "C" else gmean_vs_c(c, "slow") for c, _ in steps]

    fig, ax1 = plt.subplots(figsize=(11.8, 5.2))
    bar_cols = ["#95A5A6", "#8FAADC", "#5DADE2", "#2E86C1", "#48C9B0", "#1ABC9C", "#117864"]
    bars = ax1.bar(x, ws_vals, width=0.52, color=bar_cols, alpha=0.92, label="加权吞吐变化 %（左轴，越高越好）")
    ax1.set_ylabel("加权吞吐变化 (%)", fontsize=10.5, color="#117864", fontweight="bold")
    ax1.set_ylim(-1.0, 18.0)
    ax1.set_xticks(x)
    ax1.set_xticklabels([s[1] for s in steps], fontsize=9.0)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.set_axisbelow(True)

    for bar, v in zip(bars, ws_vals):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 0.35, f"{v:+.2f}%",
                 ha="center", va="bottom", fontsize=9.2, fontweight="bold", color="#1A1A1A")

    ax2 = ax1.twinx()
    ax2.plot(x, slow_vals, color="#C0392B", marker="o", linewidth=2.3, markersize=7,
             label="最大减速比变化 %（右轴，越负越公平）")
    ax2.set_ylabel("最大减速比变化 (%)", fontsize=10.5, color="#C0392B", fontweight="bold")
    ax2.set_ylim(-11.5, 2.5)
    for xi, sv in zip(x, slow_vals):
        ax2.text(xi, sv - 0.52, f"{sv:+.2f}%", ha="center", va="top", fontsize=8.6,
                 color="#C0392B", fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.14", facecolor="white", edgecolor="none", alpha=0.85))

    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", frameon=True, facecolor="white", edgecolor="#DDDDDD", fontsize=9.2)
    ax1.set_title("图 5  多机制跨层增量叠加对加权吞吐与核间公平性的阶梯式提升", fontsize=12.5, fontweight="bold", pad=12)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig5_incremental_stacking.png")
    plt.close(fig)

if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
    make_fig4()
    make_fig5()
    print("Generated all 5 figures in", FIG_DIR)
