# Deliverable 4: Signature Track 原型报告 — Counterfactual Physics Variants

- **选定赛道**: `Counterfactual Physics Variants`（反事实物理变体）
- **Bench Version**: `openpcb-v0.1.0` | **Judge Version**: `electrical-judge-v0.1.0` | **总耗时**: 125.07s

## 1. 赛道二选一理由 (Why Counterfactual Physics Variants for v0?)

在「Counterfactual Physics Variants（同一设计改叠层/参考平面/电流/信号速率）」与「Feedback-Controlled Repair（四种反馈受控对照）」之间，**v0 明确选择 Counterfactual Physics Variants**，理由如下：
1. **严格满足 v0 红线（零 token / 零 API 费用）且 100% 确定性**：Feedback-Controlled Repair 依赖多轮 LLM Agent 轨迹与大量 token 消耗；Counterfactual Physics Variants 完全基于确定性物理判定与本地传统布线器即可跑通全链路闭环。
2. **直击现有 PCB Benchmark 最大盲区（EFDP 实证）**：相同原理图、相同网表、相同封装位置，只改变单一物理边界条件（叠层厚度 `H`、参考平面分割、负载电流 `I`、信号边沿速率与 3W 串扰），就能让「纯 DRC 评测」与「传统几何布线器」在 **DRC 100% 全绿** 的情况下大面积电气失效！
3. **成对 Oracle 因果对照**：每个反事实变体均附带「物理修复版 Oracle」，验证题目 100% 可解且判定器无误报（Oracle 5/5 全通过）。Feedback-Controlled Repair 将作为 v1 赛道（在开放受控 API 预算后上线）。

## 2. 主榜联合通过率 vs 独立元审计层 EFDP

> **口径隔离声明**：主榜仅报 **联合通过率（L1∧L2∧L3）**；**EFDP（DRC 通过后电气失效率）** 作为独立 Meta-Benchmark 审计层指标，不参与主榜计分排序。

| 评测对象 (Solver / Reference) | KiCad 9 DRC 通过率 | 主榜：联合通过率 (Joint Pass) | Meta-Audit 独立审计层：EFDP `P(Elec Fail / DRC Pass)` |
|---|---:|---:|---:|
| **Unadapted Naive Layout (仅照搬默认布线)** | 5/5 (100%) | **1/5 (20%)** | 4/5 (80%) |
| **Freerouting CLI v2.6.0 (传统几何布线器)** | 5/5 (100%) | **0/5 (0%)** | 5/5 (100%) |
| **kicad-tools kct v0.30.0 (传统几何布线器)** | 0/5 (0%) | **0/5 (0%)** | N/A |
| **Physics-Repaired Oracle (物理感知参考解)** | 5/5 (100%) | **5/5 (100%)** | 0/5 (0%) |

## 3. 五组反事实物理变体逐项实测结果

| 变体 ID | 物理扰动 (同一原理图/封装/轮廓) | Unadapted Naive | Freerouting v2.6.0 | kct v0.30.0 | Physics Oracle |
|---|---|---|---|---|---|
| `CF0_Baseline_Nominal` | Nominal 4L FR4 (H=0.20mm, 1oz, solid GND plane, 1.0A PWR, 1.0ns 50Ω CLK, 2.7mm SIG gap) | DRC✓ / Elec✓ | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2152,E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF1_Stackup_ThickCore_H080` | Stackup dielectric H: 0.20mm -> 0.80mm (4x thicker core, Z0 target stays 50Ω ±15%) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2152,E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF2_RefPlane_Split_Slot` | Reference plane In1.Cu split by 3.0mm isolation slot at x=[26.5,29.5], y=[1,26] (bridge at y>26) | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2152,E2_RETURN_PATH_SPLIT`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF3_Current_Escalation_4A` | Operating load current PWR_5V: 1.0A -> 4.0A (max ΔT=10°C, max IR drop=0.15V) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2152`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2152,E1_IR_DROP`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF4_FastEdge_Crosstalk_05ns` | Signal edge rate 50ns -> 0.5ns with tight parallel SIG_ADC coupling (0.25mm gap over 19mm; 3W limit 0.60mm / max 8mm) | DRC✓ / Elec✗ **EFDP!** (`E5_CROSSTALK_3W_PARALLEL`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2152,E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |

## 4. 核心结论

- **EFDP 现象被 100% 复现**：对同一套电路，只改变物理条件（叠层/参考平面/电流/信号速率），传统几何布线器与未适配版面在 **KiCad 9 DRC 全绿** 的前提下，在多个反事实变体上出现严重电气失效（高 EFDP），而物理感知修复解（Oracle）全部通过（5/5 Joint Pass, 0% EFDP）。
- **这赋予了 OpenPCB 不可替代的招牌区分度**：任何只靠「刷 DRC=0」的布线器或 Agent 在本赛道上都会立刻暴露物理盲区。
