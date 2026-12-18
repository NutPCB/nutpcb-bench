# Deliverable 3: Electrical Judge v0.2 四层门禁与验证报告

- **Judge Version**: `electrical-judge-v0.2.0` | **KiCad Pin**: `kicad/kicad@sha256:e638b79b...` (`9.0.9`) | **耗时**: 39.11s

## 1. 独立门禁分层（审核修复后严格拆列）

1. **原始 KiCad 9.0.9 DRC (`kicad_raw_drc_passed`)**：纯 `kicad-cli pcb drc`（执行前强制删除旧 JSON，防 rc=3 复用陈旧结果）。
2. **L1 完整性与拓扑硬校验 (`l1_integrity_passed`)**：不可变参考网表/焊盘/器件一致性校验（防删网作弊 `L1_REF_NETLIST_TAMPERED`）、`≤ 8` 层上限、`Edge.Cuts` 真闭合环路检查、Shapely 短路检测、NetworkX 连通图、冻结 BOM 快照（含 2 oz 铜厚差价）。
3. **L2 工厂工艺底线 (`l2_fab_rules_passed`)**：线宽 `≥ 0.127 mm`、钻孔 `≥ 0.25 mm`（与原始 KiCad DRC 独立报告）。
4. **L3 电气物理代理检查 (`l3_electrical_proxy`)**：全量 Fail-Closed（声明网络缺失即判失败，不返回 999 mm/0 耦合）：
   - `E1_AMPACITY_IPC2221_PROXY`（准确标注 IPC-2221 代理公式）与 `E1_IR_DROP`（基于 KCL 节点电导矩阵求解，正确处理并联分流）
   - `E2_RETURN_PATH_SPLIT`（`unary_union` 合并几何后减除实际填充覆铜平面，对走线任意分段数学不变）
   - `E3_IMPEDANCE_MISMATCH`（Hammerstad-Jensen 微带线 / IPC-2141 带状线）
   - `E4_DECOUPLING_DISTANCE`（实测 IC 电源焊盘到电容电源焊盘的焊盘级距离）
   - `E5_HV_CLEARANCE_IPC2221` 与 `E5_CROSSTALK_NEXT_PROXY`（基于边沿速率饱和长度 `L_sat = 0.5·v_p·t_r` 与微带耦合系数 `1/(1+(D/H)^2)`）
5. **L4 实物抽检接口 (`l4_hardware_spot_check`)**：`NOT_EXECUTED_IN_V0_SIM_ONLY`（仅接口协议，未执行硬件测试）。

## 2. 正向夹具假阳性冒烟测试（小样本统计边界声明）

- **正向电气夹具结果**：`0/4` 误报，另 `1/1` 未标注夹具正确返回 `INDETERMINATE`（自包含夹具，不依赖 `smoke_test/`）。
- **统计口径诚实声明**：仅凭 `n=4` 个自设正向夹具的 0 误报，单侧 95% Clopper-Pearson 上界仍为 **`52.7%`**；本次仅作为判定器逻辑冒烟测试，**不能**用于宣称“误报率 < 5% 的止损条件已获统计证明”。

| 夹具 | 原始 KiCad DRC | L1 完整性 | L2 工艺底线 | L3 电气代理 | 结果 |
|---|---|---|---|---|---|
| `KG1_4L_MixedSignal_Clean` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (期望 `PASS`) | PASS |
| `KG2_2L_Power_Clean` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (期望 `PASS`) | PASS |
| `KG3_4L_HighCurrent_2oz` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (期望 `PASS`) | PASS |
| `KG4_2L_HV_Isolated_Clean` | PASS (err=0, unconn=0) | `PASS` | PASS | `PASS` (期望 `PASS`) | PASS |
| `KG5_Unannotated_2L_Interval` | PASS (err=0, unconn=0) | `PASS` | PASS | `INDETERMINATE` (期望 `INDETERMINATE`) | PASS |

## 3. 受控变异与对抗回归测试（含 P0-2 删网 & P0-3 走线 115 等分反例）

- **预设变异与对抗回归检出**：`13/13`；其中纯 EFDP 变异（硬门禁全通过、L3 精准拦截）：`8/8`。

| 用例 | 目标规则 | 原始 KiCad DRC | L1 完整性 | L2 工艺 | L3 电气 | EFDP | 实际触发规则 |
|---|---|---|---|---|---|---|---|
| `MUT01_L1_Open_Net` | `L1_NET_DISCONNECTED` | FAIL | FAIL | PASS | `True` | No | `L1_NET_DISCONNECTED, L2_DRC_UNCONNECTED` |
| `MUT02_L1_CrossNet_Short` | `L1_GEOM_CROSS_NET_SHORT` | FAIL | FAIL | PASS | `True` | No | `L1_GEOM_CROSS_NET_SHORT, L2_DRC_TRACKS_CROSSING` |
| `MUT03_L1_Exceeds_8Layers` | `L1_EXCEEDS_MAX_LAYERS` | PASS | FAIL | PASS | `True` | No | `L1_EXCEEDS_MAX_LAYERS` |
| `MUT04_L2_Fab_MinTrack` | `L2_FAB_MIN_TRACK` | PASS | PASS | FAIL | `False` | No | `L2_FAB_MIN_TRACK, E3_IMPEDANCE_MISMATCH` |
| `MUT05_L3_Ampacity_EFDP` | `E1_AMPACITY_IPC2221_PROXY` | PASS | PASS | PASS | `False` | **YES** | `E1_AMPACITY_IPC2221_PROXY` |
| `MUT06_L3_IR_Drop_EFDP` | `E1_IR_DROP` | PASS | PASS | PASS | `False` | **YES** | `E1_IR_DROP` |
| `MUT07_L3_ReturnPath_Split_EFDP` | `E2_RETURN_PATH_SPLIT` | PASS | PASS | PASS | `False` | **YES** | `E2_RETURN_PATH_SPLIT` |
| `MUT08_L3_Impedance_Mismatch_EFDP` | `E3_IMPEDANCE_MISMATCH` | PASS | PASS | PASS | `False` | **YES** | `E3_IMPEDANCE_MISMATCH` |
| `MUT09_L3_Decoupling_Far_EFDP` | `E4_DECOUPLING_DISTANCE` | PASS | PASS | PASS | `False` | **YES** | `E4_DECOUPLING_DISTANCE` |
| `MUT10_L3_HV_Clearance_EFDP` | `E5_HV_CLEARANCE_IPC2221` | PASS | PASS | PASS | `False` | **YES** | `E5_HV_CLEARANCE_IPC2221` |
| `MUT11_L3_Crosstalk_NEXT_EFDP` | `E5_CROSSTALK_NEXT_PROXY` | PASS | PASS | PASS | `False` | **YES** | `E5_CROSSTALK_NEXT_PROXY` |
| `MUT12_ADV_NetDeletion_P0_2` | `L1_REF_NETLIST_TAMPERED` | PASS | FAIL | PASS | `False` | No | `L1_REF_NETLIST_TAMPERED, L1_REF_NETLIST_TAMPERED, L1_REF_NETLIST_TAMPERED, E5_CROSSTALK_NET_MISSING` |
| `MUT13_ADV_SubdividedSplit_P0_3` | `E2_RETURN_PATH_SPLIT` | PASS | PASS | PASS | `False` | **YES** | `E2_RETURN_PATH_SPLIT` |
