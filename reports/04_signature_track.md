# Deliverable 4: Signature Track 原型报告 — Counterfactual Physics Variants (v0.2 公平同规格版)

- **选定赛道**: `Counterfactual Physics Variants`（反事实物理变体）
- **Bench Version**: `openpcb-v0.2.0-preview` | **Judge Version**: `electrical-judge-v0.2.0` | **耗时**: 106.71s
- **公平性与因果修复（回应独立审核 P0-1 / P1-2）**：
  1. **全选手严格共用同一份不可变 `spec.json` 与 `ref_manifest.json`**（CF3 4A 场景下 Oracle 与所有选手同在 `1.0 oz` 铜厚下评测，Oracle 通过加宽走线至 `2.25 mm` 公平达标，彻底消除铜厚差异）。
  2. **真单变量反事实因果**：CF0 设为低负载慢边沿基准（0.40 A / 50 ns），**Naive 与 Freerouting 在 CF0 均能通过**；CF1–CF4 每次仅扰动单一物理量（其中 CF4 与 CF0 的 Naive 几何**逐字节完全一致**，仅将边沿从 `50 ns` 提速至 `0.5 ns` 即触发基于 `L_sat` 的串扰失效）。
  3. **范围限定声明**：本实验为 **1 套 4 层母板 × 5 组受控反事实夹具** 的机制可行性验证，不外推为“所有真实板上的普适结论”。

## 1. 主榜联合通过率 vs 独立元审计层 EFDP

| 评测对象 (Solver / Reference) | 原始 KiCad DRC | 硬门禁 (L1∧L2) | 主榜：联合通过率 (Joint Pass) | Meta-Audit 独立审计层：EFDP |
|---|---:|---:|---:|---:|
| **Physics-Repaired Oracle (同 1oz 规格参考解)** | 5/5 | 5/5 (100%) | **5/5 (100%)** | 0/5 (0%) |
| **Unadapted Naive Layout (固定默认几何)** | 5/5 | 5/5 (100%) | **1/5 (20%)** | 4/5 (80%) |
| **Freerouting CLI v2.6.0 (传统几何布线器)** | 5/5 | 5/5 (100%) | **1/5 (20%)** | 4/5 (80%) |
| **kicad-tools kct v0.30.0 (传统几何布线器)** | 0/5 | 0/5 (0%) | **0/5 (0%)** | N/A |

## 2. 五组反事实物理变体逐项实测结果

| 变体 ID | 单一物理扰动（同一不可变规格与网表） | Unadapted Naive | Freerouting v2.6.0 | kct v0.30.0 | Physics Oracle |
|---|---|---|---|---|---|
| `CF0_Baseline_Nominal` | Nominal low-stress 4L FR4 (H=0.20mm, 1oz, solid GND, 0.40A PWR, slow 50ns edge, no controlled Z0) | DRC✓ / Elec✓ | DRC✓ / Elec✓ | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF1_Stackup_ThickCore_H080` | Perturb ONLY stackup H: 0.20 -> 0.80mm + 50Ω ±15% impedance spec (1oz, 0.40A, 50ns) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF2_RefPlane_Split_Slot` | Perturb ONLY ref plane (3mm In1.Cu GND slot at x=[29.5,32.5], y=[1,30]) + 1.0ns fast edge | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT`) | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT,E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF3_Current_Escalation_4A` | Perturb ONLY load current PWR_5V: 0.40A -> 4.0A at IMMUTABLE 1.0 oz copper (all solvers share exact 1oz spec!) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2221_PROXY,E1_IR_DROP`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2221_PROXY,E1_IR_DROP`) | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF4_FastEdge_Crosstalk_05ns` | Perturb ONLY signal edge rate: 50ns -> 0.5ns on IDENTICAL naive trace geometry (0.25mm gap, 22mm parallel) | DRC✓ / Elec✗ **EFDP!** (`E5_CROSSTALK_NEXT_PROXY`) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
