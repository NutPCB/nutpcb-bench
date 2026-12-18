# Deliverable 7: OpenPCB v0 一页可行性总结 (Go / Modify / Stop)

- **决策建议**: **GO WITH MODIFICATIONS（有条件推进至 v0.2 / v1）**
- **版本与环境**: `openpcb-v0.1.0` | `electrical-judge-v0.1.0` | `kicad/kicad:9.0` (`9.0.9`) | `Freerouting v2.6.0` | `kicad-tools v0.30.0` | **API 花费: \$0 / 0 tokens**

---

## 1. 七项交付实测结果总览

| 交付项 | 核心实测数据 | 关键结论 |
|---|---|---|
| **D1 数据漏斗审计** | `open-schematics` (n=36): KiCad9 加载 100%, DSN 就绪 50.0%, 原板 DRC 全绿 **5.6%**, 原理图-PCB 强一致 36.1%, 上游许可证抽检仅 **4/15 MIT**（8/15 无证、2/15 GPL、1/15 CC-BY-SA）。`PCBench/PCBWorld` (n=24): 100% 2L 旧版格式、**0 份原理图**、DSN 就绪 91.7%、原板 DRC 全绿 **20.8%**。 | **不可把开源抓取集直接当题库**；必须走「许可证白名单清洗 + 参数化受控真实电路母板」双轨。 |
| **D2 传统布线器天花板** | 9 块分层真实/夹具板（剥离走线重布，60s 超时）：`Freerouting v2.6.0` 连通率 **7/9 (77.8%)**（均耗时 4.9s），原板未修前 DRC 全绿 2/9；`kct v0.30.0` 连通 1/9、全绿 0/9、超时 2/9；Stock `kicad-cli` **无无头 PnS**（需编 GPLv3 `PCBWorld-Engine`）。 | 传统布线器纯几何连通极强，**纯比连通+DRC 没有壁垒**；`kct` 适合解析与工具链，不适合充当高难度布线天花板。 |
| **D3 电气判定器 v0** | 四层门禁（L1 完整性/独立拓扑+冻结 BOM、L2 容器化 KiCad9 确定性 DRC、L3 物理代理 E1–E5、L4 实物抽检接口）。已知好板假阳性 **FPR = 0.0% (0/5)**；受控变异检出 **MDR = 100.0% (11/11)**；纯 EFDP 变异 **7/7** 精准拦截。 | 确定性容器化判定器完全跑通；发现并修复了 KiCad9 加载旧文件生成随机 UUID 导致的非确定性坑。 |
| **D4 Signature 原型** | 选定 **Counterfactual Physics Variants**（零 token、100% 确定性、直击 EFDP）。5 组同图异物变体（叠层/平面分割/4A 电流/0.5ns 串扰）：`Physics Oracle` **5/5 (100% Joint, 0% EFDP)**；`Unadapted Naive` **5/5 DRC 通过但 1/5 Joint (80% EFDP)**；`Freerouting v2.6.0` **5/5 DRC 通过但 0/5 Joint (100% EFDP)**！ | **OpenPCB 核心命题得到 100% 实证**：传统几何布线器在反事实物理条件变化下 DRC 全绿却全军覆没。 |
| **D5 迷宫电流 Showcase** | 80×80mm 2L FR4，352.9mm 唯一铜箔路径（R=0.389Ω, I_LED=9.08mA），双测试点锚定迷宫墙。有效板 **L1/L2/L3 全通过（0 err, 0 unconn）**，短路/断路变异 100% 拦截，已导出 **20 份 Gerber/钻孔打包 zip**（\$4.63 冻结 BOM 估价）。 | 只传播不进主榜计分；具备直接下单打板点亮与短视频传播条件。 |
| **D6 GitHub 静态榜单** | `docs/index.html` + `docs/data.json`（零密钥、零隐藏题、醒目标注**未密封验证**、主榜联合通过率+区间、独立 Meta-Audit EFDP 层、RSI 失败池视图与全量复现索引）。 | 可直接推 GitHub Pages 占坑，满足公开展示与隐藏重跑物理隔离。 |
| **RSI v0 接口（追加）** | 已埋 `task_version`、`judge_version`、`rsi/task_registry.json`（15 题）、`rsi/judge_audit_log.json`、`rsi/failure_pool.jsonl`（37 条真实失败样本，含 16 条 EFDP），**硬锁 `auto_closed_loop=false`, `human_review_gate=REQUIRED`**。 | 为未来难度抬升与判定器审计修正留齐数据结构，不越线自动闭环。 |

---

## 2. 止损条件核查 (Stop-Loss Trigger Check)

| 止损检查项 | 触发阈值 | v0 实测状态 | 是否触发？ |
|---|---|---|---|
| KiCad 胶水层非确定性 / 无法无头运行 | 无法在容器内稳定复现 DRC | `kicad/kicad:9.0` (`9.0.9`) 稳定运行；UUID 剥离后哈希 **100% 确定性** | **未触发** |
| 电气判定器高误报或高漏报 | FPR > 5% 或核心物理变异漏检 | 实测 **FPR = 0.0% (0/5)**，**MDR = 100.0% (11/11)** | **未触发** |
| EFDP 现象不显著（DRC 已经够用） | 传统布线器在反事实物理上 EFDP < 20% | Freerouting 实测 **EFDP = 100% (5/5)**，Naive **80% (4/5)** | **未触发（强正向信号）** |
| 开源原始板可直接免清洗入库假设 | 原始存活率 < 30% 需调整建库策略 | `open-schematics` 原板 DRC 全绿仅 **5.6%** 且存在许可证清洗风险 | **触发局部修正（Modify）**：放弃无脑爬全量，改走「小而精白名单清洗 + 参数化受控真实电路母板」 |
| Stock KiCad 无头 PnS 不可用 | 无法免编译跑 KiCad PnS | 确认 Stock KiCad 9.0.9 无无头 PnS | **触发局部修正（Modify）**：v0/v1 传统基线以 Freerouting + kct 为主，若需 PnS 单独隔离容器构建 GPLv3 `PCBWorld-Engine` |

---

## 3. 下一步行动计划 (Next Steps for v0.2 → v1)

1. **扩充 Canonical + Counterfactual 题库（20–30 题，100% 清晰许可）**：基于开源白名单（MIT/CERN-OHL-P）与典型电源/高速/模拟混合母板（LDO、Buck、USB-C、SPI/I2C+ADC、CAN/RS485），为每道题补齐原理图真值、电气规格 `spec.json` 与 2–4 个反事实物理变体，物理拆分 **Public Dev** 与 **Sealed Hidden Test**。
2. **引入 L3.5 外部物理校准 + L4 首次实物抽检**：将迷宫电流板（\$2–\$5）与 1 块反事实对比板实际打样验证（飞针+红外温升+示波器），校准 L3 代理公式误差边界。
3. **汇报 API 预算后启动 v1 Agent 基线与第二招牌赛道**：待用户审批明确 token/费用上限后，在隔离容器内运行主流 LLM Agent 与 **Feedback-Controlled Repair（四种反馈受控对照）**，并开启首批人工审核的 RSI 失败案例晋级评审。
