# Deliverable 4: Signature Track 原型报告 — Counterfactual Physics Variants (v0.2.1 公平与纯净归因版)

- **选定赛道**: `Counterfactual Physics Variants`（反事实物理变体）
- **Bench Version**: `openpcb-v0.2.1-preview` | **Judge Version**: `electrical-judge-v0.2.1` | **耗时**: 100.91s
- **公平性与因果归因校正（回应复审 P0-1 / P1-R1）**：
  1. **全选手严格共用同一份不可变 `spec.json` 与 `ref_manifest.json`**（CF3 4A 场景下 Oracle 与所有选手同在 `1.0 oz` 铜厚下评测）。
  2. **去混淆归因（P1-R1 修正）**：CF2 与 CF4 已移除混杂的 `50 Ω` 阻抗约束——**CF3（纯电流 0.4 A → 4 A）与 CF4（纯边沿 50 ns → 0.5 ns）为严格单变量扰动**，而 **CF1（叠层 H + 启用 50 Ω 阻抗规格）与 CF2（参考平面分割 + 启用 1 ns 回流规格）明确标注为复合规格/机制激活**，不再笼统宣称全部场景均为单变量实验。
  3. **范围限定声明**：本实验为 **1 套 4 层母板 × 5 组受控反事实夹具** 的机制可行性验证，不外推为“所有真实板上的普适结论”。

## 1. 主榜联合通过率 vs 独立元审计层 EFDP

| 评测对象 (Solver / Reference) | 原始 KiCad DRC | 硬门禁 (L1∧L2) | 主榜：联合通过率 (Joint Pass) | Meta-Audit 独立审计层：EFDP |
|---|---:|---:|---:|---:|
| **Physics-Repaired Oracle (同 1oz 规格参考解)** | 5/5 | 5/5 (100%) | **5/5 (100%)** | 0/5 (0%) |
| **Unadapted Naive Layout (固定默认几何)** | 5/5 | 5/5 (100%) | **1/5 (20%)** | 4/5 (80%) |
| **Freerouting CLI v2.6.0 (传统几何布线器)** | 5/5 | 5/5 (100%) | **2/5 (40%)** | 3/5 (60%) |
| **kicad-tools kct v0.30.0 (传统几何布线器)** | 0/5 | 0/5 (0%) | **0/5 (0%)** | N/A |

## 2. 五组反事实物理变体逐项实测结果

| 变体 ID | 单一物理扰动（同一不可变规格与网表） | Unadapted Naive | Freerouting v2.6.0 | kct v0.30.0 | Physics Oracle |
|---|---|---|---|---|---|
| `CF0_Baseline_Nominal` | Nominal low-stress 4L FR4 (H=0.20mm, 1oz, solid GND, 0.40A PWR, slow 50ns edge, no controlled Z0) | DRC✓ / Elec✓ | DRC✓ / Elec✓ | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF1_Stackup_ThickCore_H080` | Stackup H: 0.20 -> 0.80mm AND activate 50Ω ±15% controlled-impedance spec (1oz, 0.40A, 50ns) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✓ / Elec✗ **EFDP!** (`E3_IMPEDANCE_MISMATCH`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF2_RefPlane_Split_Slot` | In1.Cu 3mm GND slot at x=[29.5,32.5], y=[1,30] AND activate 1.0ns return-path check (no Z0 constraint -> isolates return path) | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT`) | DRC✓ / Elec✗ **EFDP!** (`E2_RETURN_PATH_SPLIT`) | DRC✗ / Elec✗ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF3_Current_Escalation_4A` | Perturb ONLY load current PWR_5V: 0.40A -> 4.0A at IMMUTABLE 1.0 oz copper (all other spec fields identical to CF0) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2221_PROXY,E1_IR_DROP`) | DRC✓ / Elec✗ **EFDP!** (`E1_AMPACITY_IPC2221_PROXY,E1_IR_DROP`) | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
| `CF4_FastEdge_Crosstalk_05ns` | Perturb ONLY signal edge rate: 50ns -> 0.5ns (no Z0/ref-plane added -> pure crosstalk sensitivity on identical CF0 naive geometry) | DRC✓ / Elec✗ **EFDP!** (`E5_CROSSTALK_NEXT_PROXY`) | DRC✓ / Elec✓ | DRC✗ / Elec✓ (`L1_NET_DISCONNECTED,L1_NET_DISCONNECTED`) | DRC✓ / Elec✓ |
