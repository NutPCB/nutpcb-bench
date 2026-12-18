# Deliverable 7: OpenPCB v0.2 一页可行性总结 (Pilot Audit Remediated)

- **决策建议**:
  - 继续内部研发 & 建设反事实物理赛道：**GO**
  - 当前版本保持私有、待复审后再决定是否对外发布未密封研究预览：**HOLD PRIVATE / CONDITIONAL GO AFTER RE-AUDIT**
  - 作为大规模正式科学 Benchmark 对外发布：**NO-GO（样本量与物理校准尚不足）**
- **版本与环境**: `openpcb-v0.2.0-preview` | `electrical-judge-v0.2.0` | `kicad/kicad@sha256:e638b79b...` (`9.0.9`) | `Freerouting v2.6.0` | `kicad-tools v0.30.0` | **API 花费: \$0 / 0 tokens**

---

## 1. 独立审核（dbc2471）全部 P0 / P1 / P2 修复验收

| 审核项 | 原问题 | v0.2 修复与实测验证 |
|---|---|---|
| **🔴 P0-1 Oracle 不公平比较** | CF3 规格为 1 oz，Oracle 暗中改用 2 oz | 全选手强制共用同一不可变 `spec.json`；CF3 在 **1.0 oz** 下 Oracle 通过 `2.25 mm` 走线公平达到 `5/5 (100%)`；冻结 BOM 同步加入 2 oz 差价。 |
| **🔴 P0-2 删网绕过判定器** | 删除 `SIG_ADC` 后 L1/L2/L3 全通过 | L1 新增不可变 `reference_manifest` 网表/焊盘/器件一致性校验（`L1_REF_NETLIST_TAMPERED`）；L3 全量改为 Fail-Closed（缺网报 `E*_NET_MISSING`）。Live 对抗回归通过。 |
| **🔴 P0-3 走线分段绕过平面分割** | 115 等分后未覆盖长度从 3 mm 变 0 mm | L3 改为 `unary_union` 合并几何后再减除实际填充覆铜平面；实测 1 段与 115 等分均精准报 `3.000 mm` 未覆盖并判失败。 |
| **🔴 P0-4 旧 DRC 复用与确定性夸大** | 报错时复用旧 JSON；夸大 100% 确定性 | `run_kicad_drc` 执行前强制删旧文件并检查 `returncode == 0`（Live 损坏板测试通过）；诚实限定确定性范围（15/15 自建夹具与 23/24 PCBench 稳定，1/24 `navelino_navelino/raw.kicad_pcb` 存在 KiCad 上游抖动）。 |
| **🟠 P1-1 数字外推与 KG5 依赖** | 0/4 正向夹具外推为 FPR<5%；KG5 依赖 `smoke_test/` | 补齐自包含 `KG5`；诚实标注 0/4 单侧 95% Clopper-Pearson 上界为 **52.7%**（仅冒烟测试）；`rsi/failure_pool.jsonl` 按 `failure_origin` 区分真实板与夹具失败。 |
| **🟠 P1-2 反事实因果缺陷** | Freerouting 在 CF0 即失败；CF4 同时改边沿与间距 | CF0 改为低应力基准（0.40 A / 50 ns），**Naive 与 Freerouting 在 CF0 均通过（1/1）**，在 CF1–CF4 均 DRC 通过但物理失效（EFDP **4/5 = 80%**）；CF4 在与 CF0 **完全相同几何**下仅提速 `50 ns -> 0.5 ns` 触发基于 `L_sat` 的串扰失效。 |
| **🟠 P1-3 L3 公式命名与拆列汇报** | IPC-2221 误标 IPC-2152；串联加总 IR；中心距去耦 | 改名 `E1_AMPACITY_IPC2221_PROXY`；升级为 KCL 节点电导矩阵压降求解、焊盘级去耦距离、边沿速率串扰代理、`Edge.Cuts` 真闭合环路校验；独立拆列 Raw KiCad DRC / L1 / L2 Fab / L3 / L4。 |
| **🟠 P1-4 许可证表述与口径** | “许可证清洗”过重；57.4% 误差；未区分 raw/processed | 改为“上游授权状态不完整，存在再分发风险”；修正 `677/1182 = 57.3%`、标明 PCBench 抽样含 18 processed + 6 raw；新增根 `LICENSE`（MIT）与 `THIRD_PARTY_NOTICES.md`。 |
| **🟠 P1-5 干净安装与锁版本** | `pyproject.toml` 多顶层包报错；缺镜像 digest 与锁文件 | 修正 `[tool.setuptools.packages.find]` 验证 `uv pip install -e .` 通过；锁定 KiCad SHA-256 digest 与 `requirements.lock.txt`；验收测试改为 Live 在线执行。 |
| **🟡 P2-1 迷宫 J1 孔距与措辞** | `J1` 标 2.54 mm 实际 4.00 mm；“可直接点亮”过早 | 修正 `J1` 焊盘与钻孔为精确 **`2.54 mm`**（Live 测试通过）；措辞改为“待实物打样验证的制造原型”，如实汇报 DRC 警告数。 |

---

## 2. 止损条件与当前诚实定位

- **已验证可行**：容器化 KiCad 9.0.9 管线、可解释四层门禁、防作弊网表一致性、几何分段不变性、以及 1 套母板 × 5 组同规格单变量反事实物理机制（Oracle 5/5 vs Naive 1/5 vs Freerouting 1/5，EFDP 80%）。
- **尚未证明（不越界宣称）**：`n=4` 正向夹具的 0 误报**尚未**在统计意义上证明 FPR < 5%；`n=9` 真实板不足以定论传统布线器全局上限；L3 仍为 2D/2.5D 物理代理，尚未经过 3D EM 仿真或 L4 实物打样校准。

## 3. 下一步（v0.3 → v1）

1. 完成本次 `v0.2` 私有仓复审，确认全部 P0/P1 修复闭环；公开前另行决定是否清理 Git 历史中的个人邮箱。
2. 扩充清晰许可证与原理图真值的多母板 Canonical + Counterfactual 题库（目标 ≥ 25 块独立电路板、≥ 60 个正向/反事实样本），以将 95% 误报率统计上界压低至目标阈值内。
3. 安排迷宫板与 1 块反事实对比板的首次 L4 实物打样测量（飞针 + 红外温升 + 示波器），校准 L3 物理代理误差；再在审批 API 预算后启动 v1 LLM Agent 与 Feedback-Controlled Repair 赛道。
