# 双核共享存储系统的跨层协同预取架构（gem5 RISC-V O3）

本仓库包含《现代 SoC 芯片架构设计》课程项目的全部仿真源代码、差异补丁、双核稳态基准测试程序、批量实验调度脚本与定版实验数据（基于 gem5 v25.1.0.1 RISC-V O3 平台）。

---

## 一、核心架构与四项协同改进

围绕预取请求从私有 L2 生成、经共享 L3 填充到 DDR3 主存读取的访存路径，我们在请求对象中附加 7 位跨层元信息（核编号 1 位、三路预取器来源 3 位、置信度 1 位、L2 需求合并标记 1 位、流式标记 1 位），在四个存储环节实现逐级协同控制：

```mermaid
flowchart LR
    A["L2 预取选择<br/>512 项发行表反馈<br/>暂停低效与快速恢复"] --> B["L2 预取距离<br/>32 项指令步长表<br/>按迟到率动态外推"]
    B --> C["共享 L3 填充<br/>256 项 1/8 采样<br/>流式预取直接旁路"]
    C --> D["DDR3 读调度<br/>需求读优先激活<br/>已开行同页顺带读"]
```

1. **改进一 · L2 预取命中反馈与低效预取器暂停（`S3`，借鉴 Alecto [1] 与 BOP [2]）**：每核设 512 项直接映射发行记录表，在 L2 真实预取命中与缺失队列合并时归属对应子预取器；每发出 32 次命中率低于 25% 则暂停该路并保留 1/16 试探，凭 8 位近期记录（近 8 次命中 ≥ 3 次）快速恢复启用。
2. **改进二 · 基于需求合并率的预取距离动态调节（`S4_v2`，借鉴 FDP [3]）**：每 256 周期按需求追上比例计算迟到率，在迟到率 ≥ 15%、平滑准确率 ≥ 40% 且主存读队列平均占用低于 26 项时，借助每核 32 项指令步长表在同一 4 KiB 页内动态多提前 1–6 步。
3. **改进三 · 共享 L3 复用采样与流式预取旁路（`S2_v2`，借鉴 DIP [4] 与 RRIP [5]）**：每核设 256 项采样记录表，每 8 次 L3 预取填充抽 1 次正常写入并监测二次命中；满 16 个样本二次命中率低于 12.5% 时判为流式，其余 7/8 预取经临时缓冲直接旁路回私有 L2，不修改共享 L3 每行标签。
4. **改进四 · DDR3 需求优先与同页预取顺带调度（`S5`，借鉴 PADC [6]）**：内存控制器依据跨层信息区分未合并的预取读与需求读，按“已开行需求读 → 已开行同页预取顺带读 → 需等待或开新行的需求读（平手优先排队延迟更长的核心）→ 原有调度”四级顺序仲裁。

新增片上存储合计约 **3.1 KiB**（不足 2 MiB 共享 L3 容量的 0.16%），无需扩展共享 L3 原有标签阵列。

---

## 二、核心实验结果（16 组双核稳态测试算术平均，相对双核基线）

仿真平台为双核 1 GHz RISC-V O3、私有 256 KiB 8 路 L2（20 MSHR）、共享 2 MiB 16 路 SRRIP L3、DDR3_1600（正常 5.0 ns / 受限 7.5 ns 两档带宽），并行预热 15 万周期后测量 50 万周期稳态区间，覆盖 8 对双核并发组合 × 2 档带宽共 16 组稳态测试（累计完成 442 组仿真，完整数据见 `data/results_v2.csv`）。

| 方案配置 | 说明 | 加权吞吐 | 最大减速比 | L2 需求缺失延迟 | DRAM 读取量 | 高于基线组数 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 固定周期预取配额（`D`） | L2 按周期限制每核预取配额 | −7.21% | +15.31% | +4.97% | −10.22% | 0 / 16 |
| L3 低优先级插入（`E`） | 低置信预取以最低保留优先级入 L3 | +1.24% | −0.72% | −2.64% | +3.02% | 10 / 16 |
| 改进一（`S3`） | L2 命中反馈与低效预取器暂停 | +2.03% | −1.14% | −8.62% | −14.49% | 7 / 16 |
| 改进二（`S4_v2`） | 按需求合并率动态调节预取距离 | +5.05% | −1.84% | +3.18% | +5.63% | 12 / 16 |
| 改进三（`S2_v2`） | 共享 L3 复用采样与流式旁路 | +1.89% | −0.02% | −3.23% | +7.06% | 8 / 16 |
| 改进四（`S5`） | DDR3 需求优先与同页顺带调度 | +0.64% | −0.92% | −5.10% | +0.64% | 13 / 16 |
| 关闭同页顺带读（`S5_v2`） | 消融：禁止已开行预取顺带读 | −18.85% | +45.04% | +16.62% | −19.64% | 4 / 16 |
| 不含低效暂停（`BEST_245`） | 消融：关闭改进一，开启后三项 | +9.04% | −4.64% | −7.33% | +11.82% | 14 / 16 |
| **四项联合方案（`BEST_2345`）** | **同时开启四项跨层协同机制** | **+15.51%** | **−8.10%** | **−11.07%** | **+0.39%** | **14 / 16** |

---

## 三、仓库目录结构

| 目录 / 文件 | 内容说明 |
| :--- | :--- |
| `gem5/` | 最终方案修改后的 gem5 v25.1.0.1 源码（`src/mem/` 10 个文件）、核心头文件 `course_v2.hh`、自动注入脚本 `install_v2.py` 与差异补丁 `changes_v2_vs_1217.diff` |
| `experiments/` | 双核系统配置 `system24.py`、持续运行基准内核 `bench24.c` 与编译脚本 `bench24.sh`、并行批量运行脚本 `run_v2.py`、统计导出脚本 `export_v2.py` |
| `data/` | 定版实验统计数据：`results_v2.csv`（442 组）、`results24.csv`（134 组）与 `results_1217.csv` |
| `scripts/` | 实验结果核验与图表绘制脚本：`plot_report_figs.py`、`analyze24.py`、`audit24.py` |
| `baselines/` | 前两阶段基线代码：`stage1_1217_hybrid/`（单核三路混合预取原型）与 `stage2_1224_dualcore/`（双核固定配额与 L3 插入基线） |

---

## 四、复现步骤（Linux / WSL2 Ubuntu）

1. **注入第一阶段三路混合预取器**：在纯净 gem5 v25.1.0.1 源码根目录执行：
   ```bash
   python3 baselines/stage1_1217_hybrid/install.py <gem5源码目录>
   ```
2. **应用跨层协同补丁并编译 RISC-V 仿真器**：将 `gem5/src/mem/` 覆盖至 `<gem5源码目录>/src/mem/`（或运行 `gem5/install_v2.py`），编译 `gem5.opt`：
   ```bash
   scons build/RISCV/gem5.opt -j$(nproc)
   ```
3. **编译双核稳态基准测试程序**：安装 `riscv64-linux-gnu-gcc` 后运行：
   ```bash
   bash experiments/bench24.sh
   ```
4. **运行批量双核仿真并导出数据**：
   ```bash
   python3 experiments/run_v2.py
   python3 experiments/export_v2.py
   ```
5. **重新绘制实验分析图**：
   ```bash
   python3 scripts/plot_report_figs.py
   ```

---

## 五、参考文献

[1] M. Li, Q. Zhang, Y. Ren, and Z. Xie, "Integrating Prefetcher Selection with Dynamic Request Allocation Improves Prefetching Efficiency," in *Proc. 31st IEEE Int. Symp. High-Performance Computer Architecture (HPCA)*, 2025. [arXiv:2503.19390](https://arxiv.org/abs/2503.19390)

[2] P. Michaud, "Best-Offset Hardware Prefetching," in *Proc. 22nd IEEE Int. Symp. High-Performance Computer Architecture (HPCA)*, 2016, pp. 469–480. [DOI: 10.1109/HPCA.2016.7446087](https://doi.org/10.1109/HPCA.2016.7446087)

[3] S. Srinath, O. Mutlu, H. Kim, and Y. N. Patt, "Feedback Directed Prefetching: Improving the Performance and Bandwidth-Efficiency of Hardware Prefetchers," in *Proc. 13th IEEE Int. Symp. High-Performance Computer Architecture (HPCA)*, 2007, pp. 63–74. [DOI: 10.1109/HPCA.2007.346185](https://doi.org/10.1109/HPCA.2007.346185)

[4] M. K. Qureshi, A. Jaleel, Y. N. Patt, S. C. Steely Jr., and J. S. Emer, "Adaptive Insertion Policies for High Performance Caching," in *Proc. 34th Annu. Int. Symp. Computer Architecture (ISCA)*, 2007. [DOI: 10.1145/1273440.1250709](https://doi.org/10.1145/1273440.1250709)

[5] A. Jaleel, K. B. Theobald, S. C. Steely Jr., and J. Emer, "High Performance Cache Replacement Using Re-Reference Interval Prediction (RRIP)," in *Proc. 37th Annu. Int. Symp. Computer Architecture (ISCA)*, 2010. [DOI: 10.1145/1816038.1815971](https://doi.org/10.1145/1816038.1815971)

[6] C. J. Lee, O. Mutlu, V. Narasiman, and Y. N. Patt, "Prefetch-Aware DRAM Controllers," in *Proc. 41st Annu. IEEE/ACM Int. Symp. Microarchitecture (MICRO)*, 2008, pp. 200–209. [DOI: 10.1109/MICRO.2008.4771791](https://doi.org/10.1109/MICRO.2008.4771791)
