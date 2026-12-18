# Deliverable 3: Electrical Judge v0 四层门禁与验证报告

- **Judge Version**: `electrical-judge-v0.1.0` | **KiCad Pin**: `kicad/kicad:9.0` (`9.0.9`) | **总耗时**: 31.44s

## 1. 四层门禁架构 (Four-Layer Verification Gate)

1. **L1 完整性与拓扑硬校验 (`L1_integrity`)**：KiCad 9.0.9 headless 加载、层数硬上限（`≤ 8` 层，拦截七八十层板）、闭合 `Edge.Cuts` 轮廓、独立 Python/Shapely 同层跨网络短路检测、NetworkX 独立连通性图校验、冻结 BOM 快照估价（禁止实时价格）。
2. **L2 工厂 DRC 硬校验 (`L2_factory_drc`)**：容器化 KiCad 9.0.9 `kicad-cli pcb drc`（UUID 剥离规范化，100% 确定性哈希），叠加标准制板能力底线（线宽 `≥ 0.127 mm`、钻孔 `≥ 0.25 mm`）。
3. **L3 电气代理检查 (`L3_electrical_proxy`)**：保留逐条物理归因日志与坐标：
   - `E1_AMPACITY_IPC2152` / `E1_IR_DROP`：IPC-2152/2221 载流温升（ΔT）与直流压降
   - `E2_RETURN_PATH_SPLIT`：高速边沿信号在参考平面层（`In1.Cu`/`B.Cu`）的连续覆盖率与跨分割检测
   - `E3_IMPEDANCE_MISMATCH`：Hammerstad-Jensen 微带线 / IPC-2141 带状线特征阻抗 `Z0` 与叠层匹配
   - `E4_DECOUPLING_DISTANCE`：去耦电容到 IC 电源引脚的物理回路距离
   - `E5_HV_CLEARANCE_IPC2221` / `E5_CROSSTALK_3W_PARALLEL`：IPC-2221B 高压电气间隙与 3W 串扰并行耦合长度
   - **无法判定报区间**：缺少电气规格书的板子显式返回 `INDETERMINATE`，主榜以 `[lower, upper]` 区间报告，绝不伪造通过。
4. **L4 实物抽检接口 (`L4_hardware_spot_check`)**：定义标准 JSON 协议（飞针连通/绝缘、额定电流红外温升、TDR 阻抗与示波器眼图），v0 标注 `NOT_EXECUTED_IN_V0_SIM_ONLY` 并联动 Gerber 可制造门禁。

## 2. 已知好板假阳性测试 (Known-Good False Positive Test)

- **假阳性率 (FPR)**: **0.0% (0/5)**

| 样本 | L1 完整性 | L2 工厂 DRC | L3 电气代理 | 结果 |
|---|---|---|---|---|
| `KG1_4L_MixedSignal_Clean` | `PASS` | `PASS` (err=0, unconn=0) | `PASS` (期望 `PASS`) | PASS (无误报) |
| `KG2_2L_Power_Clean` | `PASS` | `PASS` (err=0, unconn=0) | `PASS` (期望 `PASS`) | PASS (无误报) |
| `KG3_4L_HighCurrent_2oz` | `PASS` | `PASS` (err=0, unconn=0) | `PASS` (期望 `PASS`) | PASS (无误报) |
| `KG4_2L_HV_Isolated_Clean` | `PASS` | `PASS` (err=0, unconn=0) | `PASS` (期望 `PASS`) | PASS (无误报) |
| `KG5_RealFixture_Unannotated_Interval` | `PASS` | `PASS` (err=0, unconn=0) | `INDETERMINATE` (期望 `INDETERMINATE`) | PASS (无误报) |

## 3. 变异测试结果 (Controlled Mutation Testing & EFDP Proof)

- **变异检出率 (Mutation Detection Rate)**: **100.0% (11/11)**
- **纯 EFDP 变异验证（KiCad 9 DRC 通过但电气判定精准拦截）**: **7/7**

| 变异用例 | 目标规则 | KiCad DRC | 电气判定 | EFDP 触发 | 实际触发规则 | 检出 |
|---|---|---|---|---|---|---|
| `MUT01_L1_Open_Net` | `L1_NET_DISCONNECTED` | FAIL | `True` | No | `L1_NET_DISCONNECTED, L2_DRC_UNCONNECTED` | PASS |
| `MUT02_L1_CrossNet_Short` | `L1_GEOM_CROSS_NET_SHORT` | FAIL | `True` | No | `L1_GEOM_CROSS_NET_SHORT, L2_DRC_SHORTING_ITEMS` | PASS |
| `MUT03_L1_Exceeds_8Layers` | `L1_EXCEEDS_MAX_LAYERS` | FAIL | `True` | No | `L1_EXCEEDS_MAX_LAYERS` | PASS |
| `MUT04_L2_Fab_MinTrack` | `L2_FAB_MIN_TRACK` | FAIL | `False` | No | `L2_FAB_MIN_TRACK, E3_IMPEDANCE_MISMATCH` | PASS |
| `MUT05_L3_Ampacity_EFDP` | `E1_AMPACITY_IPC2152` | PASS | `False` | **YES (EFDP)** | `E1_AMPACITY_IPC2152` | PASS |
| `MUT06_L3_IR_Drop_EFDP` | `E1_IR_DROP` | PASS | `False` | **YES (EFDP)** | `E1_IR_DROP` | PASS |
| `MUT07_L3_ReturnPath_Split_EFDP` | `E2_RETURN_PATH_SPLIT` | PASS | `False` | **YES (EFDP)** | `E2_RETURN_PATH_SPLIT` | PASS |
| `MUT08_L3_Impedance_Mismatch_EFDP` | `E3_IMPEDANCE_MISMATCH` | PASS | `False` | **YES (EFDP)** | `E3_IMPEDANCE_MISMATCH` | PASS |
| `MUT09_L3_Decoupling_Far_EFDP` | `E4_DECOUPLING_DISTANCE` | PASS | `False` | **YES (EFDP)** | `E4_DECOUPLING_DISTANCE` | PASS |
| `MUT10_L3_HV_Clearance_EFDP` | `E5_HV_CLEARANCE_IPC2221` | PASS | `False` | **YES (EFDP)** | `E5_HV_CLEARANCE_IPC2221` | PASS |
| `MUT11_L3_Crosstalk_3W_EFDP` | `E5_CROSSTALK_3W_PARALLEL` | PASS | `False` | **YES (EFDP)** | `E5_CROSSTALK_3W_PARALLEL` | PASS |

## 4. 判定器局限与 RSI 审计接口

- L3 属于**物理近似代理检查**（2D/2.5D 闭式公式与几何投影），尚未替代 3D 全波 EM / SPICE 瞬态仿真；因此在高阶高速差分/电源完整性场景需通过 L4 实物抽检或外部场求解器校准。
- 本次验证结果已写入 `rsi/judge_audit_log.json`，且所有 EFDP 样本均写入 `rsi/failure_pool.jsonl`（`auto_closed_loop=false`, `human_review_gate=REQUIRED`）。
