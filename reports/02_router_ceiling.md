# Deliverable 2: 传统布线器天花板基线报告 (Traditional Router Ceiling)

- **Bench Version**: `openpcb-v0.2.1-preview` | **KiCad DRC Pin**: `9.0.9` | **单板超时预算**: `60s` | **总耗时**: 314.04s
- **评估对象**: 9 块分层真实板/夹具板（先用 `pcbnew` 剥离全部已有走线与过孔，再由传统布线器从零布线，最后用容器化 KiCad 9.0.9 DRC + Electrical Judge v0 统一判定）。

## 1. 总体天花板汇总 (Aggregate Ceiling)

| 传统布线器 | 版本 | 100% 连通率 (0 Unconn) | KiCad 9 DRC 全绿率 | 平均布线耗时 | 联合通过率区间 (未标注电气规格) |
|---|---|---:|---:|---:|---|
| **Freerouting CLI** | `v2.6.0` | 7/9 (77.8%) | **2/9 (22.2%)** | 4.071s | `[0.0, 0.2222]` |
| **kicad-tools (`kct route`)** | `v0.30.0` (`negotiated`) | 1/9 (11.1%) | **0/9 (0.0%)** | 21.802s | `[0.0, 0.0]` |
| **KiCad PnS (Headless)** | Stock KiCad `9.0.9` | N/A (不支持无头调用) | N/A | N/A | 需编译 `PCBWorld-Engine` (GPLv3 C++ fork) |

> **KiCad PnS 实测卡点如实报告**：官方标准 KiCad 9.0.9（`kicad-cli` + `pcbnew` Python API）**不暴露无头 Push-and-Shove 自动布线接口**（`PNS::ROUTER` 绑定在交互式 GUI 工具层）。这也是 `LGAI-Research/PCBWorld` 必须 fork KiCad C++ 源码编译 `PCBWorld-Engine`（GPLv3）的根本原因。外部文献参考（*非本地重跑*，来自 PCBWorld arXiv:2607.05915 Table 3, D3-A 99 块小板）：Freerouting CP=0.80, KRT CP=0.74, PPO+PnS CP=0.86, GPT-5.4+PnS CP=0.65。

## 2. 按复杂度分层对比 (Ceiling by Complexity Tier)

- **Freerouting CLI**: `{"T1_Simple": {"n": 4, "drc_clean": 2, "zero_unconn": 3}, "T2_Medium": {"n": 3, "drc_clean": 0, "zero_unconn": 2}, "T3_Hard": {"n": 2, "drc_clean": 0, "zero_unconn": 2}}`
- **kicad-tools (`kct`)**: `{"T1_Simple": {"n": 4, "drc_clean": 0, "zero_unconn": 1}, "T2_Medium": {"n": 3, "drc_clean": 0, "zero_unconn": 0}, "T3_Hard": {"n": 2, "drc_clean": 0, "zero_unconn": 0}}`

## 3. 逐板实测明细 (Per-Board Empirical Results)

| Task ID | 复杂度层级 | 规格 (层数/网络) | Freerouting v2.6.0 | kct v0.30.0 (`negotiated`) |
|---|---|---|---|---|
| `canon_fix_pcbw_fix_02_crossover_board` | `T1_Simple` | 2L / 3 nets | PASS (err=0, unconn=0, 2.679s) | FAIL (err=0, unconn=7, 4.745s) |
| `real_pcbench_t1_simple_pcb_005_easy_kitspace_grove_` | `T1_Simple` | 2L / 4 nets | PASS (err=0, unconn=0, 2.488s) | FAIL (err=0, unconn=2, 5.149s) |
| `real_pcbench_t1_simple_pcb_020_not_in_d3_Practicas-` | `T1_Simple` | 2L / 4 nets | FAIL (err=1, unconn=0, 2.198s) | FAIL (err=1, unconn=0, 2.277s) |
| `real_pcbench_t2_medium_pcb_019_not_in_d3_Hardware_P` | `T2_Medium` | 2L / 8 nets | FAIL (err=5, unconn=0, 2.487s) | FAIL (err=14, unconn=39, 21.114s) |
| `real_pcbench_t2_medium_pcb_011_medium_kitspace_esp8` | `T2_Medium` | 2L / 10 nets | FAIL (err=102, unconn=0, 3.184s) | FAIL (err=24, unconn=37, 12.375s) |
| `real_pcbench_t3_hard_pcb_016_hard_fan_controller_` | `T3_Hard` | 2L / 37 nets | FAIL (err=3, unconn=0, 3.695s) | FAIL (err=5, unconn=68, 22.154s) |
| `real_pcbench_t3_hard_pcb_018_not_in_d3_16x12-bits` | `T3_Hard` | 2L / 46 nets | FAIL (err=26, unconn=0, 3.013s) | FAIL (err=None, unconn=None, 60.0s) |
| `real_opensch_t2_medium_os_015_LordsBoards_OPT40` | `T2_Medium` | 4L / 7 nets | FAIL (err=119, unconn=1, 3.651s) | FAIL (err=4, unconn=27, 8.404s) |
| `real_opensch_t1_simple_os_035_koki0517_ThylaThy` | `T1_Simple` | 2L / 11 nets | FAIL (err=1, unconn=7, 13.248s) | FAIL (err=None, unconn=None, 60.0s) |

## 4. 关键工程发现（小样本 n=9 限定结论）

1. **本组小样本（n=9）仅作传统布线器可行性摸底，不足以确定传统布线器在大规模真实板上的能力上限**：Freerouting 在几何连通上达到 7/9（4.071s 均耗时），而 `kct` 为 1/9，说明 `kct` 现阶段更适合做解析/辅助工具而非高难度布线天花板。
2. **原始真实板的既有封装 DRC 噪音**：部分抽样板（含 PCBench `processed`/`raw`）自带非布线类历史 DRC 报错，因此正式 Canonical Suite 必须经过清洗基线确认（原板参考解保证 DRC=0）。
3. **不可变参考网表一致性与区间报告已统一接入**：本赛道与 Signature Track 一致，每块板均强制比对 `reference_manifest`（防删网作弊）；因真实开源板缺乏电流/边沿速率/特征阻抗规格，Electrical Judge 严格输出 `L3=INDETERMINATE` 并以 `[0.0, hard_gate_pass_rate]` 区间上报，不伪造电气通过分。
