# Deliverable 1: OpenPCB v0 数据漏斗审计报告 (Data Funnel Audit Report)

- **Bench Version**: `openpcb-v0.1.0` | **Judge Version**: `electrical-judge-v0.1.0` | **KiCad Pin**: `kicad/kicad:9.0` (`9.0.9`)
- **审计耗时**: 231.78s（零 API 费用，零外部 token）

## 1. 数据源概览与许可证审计 (License & Provenance Audit)

| 数据源 | 总体规模 | 宣称许可证 | 实测抽样上游许可证/风险 | 可直接进入主榜？ |
|---|---:|---|---|---|
| `bshada/open-schematics` (HF) | 87,931 条 (355 GB) | `CC-BY-4.0` (Dataset Card) | 抽检 15 个上游 GitHub 仓库：{"MIT": 4, "NOASSERTION/NONE": 8, "GPL-3.0": 2, "CC-BY-SA-4.0": 1}。**高风险：存在许可证清洗（license laundering）**——数据集卡片统一标 `CC-BY-4.0`，但原始仓库含无许可证（All Rights Reserved）、GPL/CERN-OHL、及 404 已删库。 | **不可直接全量使用**，必须逐仓白名单核验（MIT/Apache-2.0/BSD/CERN-OHL-P/CC-BY） |
| `PCBench/PCBench` (PCBWorld D3 上游) | 2365 块 `.kicad_pcb` | `MIT` (仓库壳) | 仓库内仅含 `.kicad_pcb`，**缺失 `.kicad_sch` 原理图**（有原理图的目录数：0）；同样未逐板保留原始硬件作者 SPDX 清单。 | **仅可作纯布线基线/研究参考**，正式公开题库须补充原始许可证溯源 |
| `LGAI-Research/PCBWorld` | 代码+合成器+D3 索引（677 块） | 环境 `BSD-3-Clause` / 引擎 `GPLv3` / 模型权重 `EXAONE 1.2 NC` | 严格区分：环境代码可复用；引擎为 GPLv3（若静态/动态链接需遵循传染性）；HF 权重为 **Non-Commercial (NC)** 禁止商用。 | 环境与 D3 索引可参考；**不直接使用 NC 权重** |

## 2. 端到端数据漏斗与存活率 (End-to-End Survival Funnel)

| 漏斗阶段 | `open-schematics` (n=36) | `PCBench/PCBWorld` (n=24) | `PCBWorld Fixtures` (n=4) |
|---|---:|---:|---:|
| 0. 原始抽样 | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 1. 含 `.kicad_pcb` 文件 | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 2. KiCad 9.0.9 Headless 加载成功 | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 3. 几何与范围有效 (≤8层, Edge.Cuts, ≥2网络) | 29 (80.6%) | 23 (95.8%) | 1 (25.0%) |
| 4. Specctra DSN 可导出 (传统布线器就绪) | **18 (50.0%)** | **22 (91.7%)** | **1 (25.0%)** |
| 5. 原板参考布线 KiCad 9 DRC 全绿 (0 err, 0 unconn) | **2 (5.6%)** | **5 (20.8%)** | 1 (25.0%) *(未布线夹具)* |

> **PCBWorld 全量 D3 历史漏斗对照**：`PCBench/PCBench` 原始约 1,182 块板 -> 经过 PCBWorld `convert_v9` + `drc_fix_v9` + `sort_prefix` 筛选后，最终存活进入 `d3.json` 共 **677 块（57.4%）**（Easy train=99/test D3-A=99, Medium train=286/test D3-B=10, Hard train=292/test D3-C=10）。

## 3. Netlist 一致性审计 (Schematic ↔ PCB Consistency)

- **`open-schematics`**:
  - 含原理图条目：36 / 36
  - `kicad-cli sch export netlist` 成功导出：31 / 36（早期 KiCad 5 `.sch` 或缺符号库/层次子页导致导出失败）
  - 位号集合平均 Jaccard：`0.628`；网络名平均覆盖率：`0.586`
  - **强一致率 (Ref Jaccard ≥ 0.8 且 Net Overlap ≥ 0.8)**：**13 / 36 (36.1%)**
  - **典型根因**：`open-schematics` 将仓库里单个 `.kicad_sch` 与同一仓库内任意 `.kicad_pcb` 粗配对（例如多板项目、教学多课次仓库、符号库演示仓库），导致原理图与 PCB 经常并非一一对应！
- **`PCBench/PCBWorld`**:
  - 含原理图目录数：**0**。PCBench/PCBWorld 仅存 `.kicad_pcb`，**无法验证原理图-PCB 网表一致性**，仅能将 PCB 自身 pad net 声明视为既定网表。

## 4. 复杂度分层与版本漂移 (Complexity Tiering & Version Drift)

- **open-schematics 复杂度分布**: `{"T2_Medium": 12, "EXCLUDED_DEGENERATE": 7, "T3_Hard": 15, "T1_Simple": 2}` | 层数分布: `{"2L": 31, "4L": 4, "6L": 1}` | 文件版本前缀: `{"2024": 11, "2022": 6, "2017": 1, "2021": 18}`
- **PCBench/PCBWorld 复杂度分布**: `{"T1_Simple": 10, "T2_Medium": 7, "T3_Hard": 6, "EXCLUDED_DEGENERATE": 1}` | 层数分布: `{"2L": 24}` | 文件版本前缀: `{"4": 9, "2017": 15}`
- **超层数红线执行**：抽样中未见 70–80 层板，但判定器与入库管线已在代码级硬锁 `copper_layers <= 8`，超 8 层板一律归入 `EXCLUDED_GT8L` 不进主榜。
- **KiCad 胶水层确定性坑实证**：在 KiCad 9.0.9 headless 加载旧格式文件时，KiCad 每次加载会为缺失 UUID 的字段生成随机 UUID，导致原始 DRC JSON 字节级哈希非确定性；经 `openpcb.kicad_runner.canonicalize_drc()` 剔除 UUID 并排序后实现 **100% 确定性复现**。

## 5. 审计结论与对 OpenPCB v0 的直接约束

1. **不能直接把 `open-schematics` 或 `PCBench` 当现成题库**：原始板子在 KiCad 9.0.9 下原板 DRC 全绿率极低（`open-schematics`: 5.6%, `PCBench`: 20.8%），且 `open-schematics` 存在严重的原理图-PCB 错配与许可证清洗问题。
2. **可行路径**：v0 应以「**白名单开源板清洗 + 参数化受控真实电路母板（Canonical Suite）**」双轨并进——既保留真实开源板压力测试（验证路由器与判定器面对真实 messy 几何的鲁棒性），又保证主榜题库 100% 具备清晰许可证、原理图/网表真值、以及已知电气规格（电流、速率、叠层）。
3. **RSI 接口已落盘**：已将 5 条真实数据漏斗失败案例以结构化 JSONL 写入 `rsi/failure_pool.jsonl`（`candidate_status=PENDING_HUMAN_REVIEW`, `human_review_gate=REQUIRED`, `auto_promoted=false`）。
