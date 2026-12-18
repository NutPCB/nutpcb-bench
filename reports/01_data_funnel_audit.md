# Deliverable 1: OpenPCB v0 数据漏斗审计报告 (Data Funnel Audit Report)

- **Data Capture Version**: `openpcb-v0.1.0` (`results/01_data_funnel_audit.json`, captured 2026-12-18) | **Script & Report Revision**: `openpcb-v0.2.1-preview` (`electrical-judge-v0.2.1`) | **KiCad Pin**: `kicad/kicad@sha256:e638b79b...` (`9.0.9`)
- **审计耗时**: 231.78s（零 API 费用，零外部 token；原始抽样于 2026-12-18 获取，未随仓库再分发）

## 1. 数据源概览与许可证审计 (License & Provenance Audit)

| 数据源 | 总体规模 | 宣称许可证 | 实测抽样上游许可证/风险 | 可直接进入主榜？ |
|---|---:|---|---|---|
| `bshada/open-schematics` (HF) | 87,931 条 (355 GB) | `CC-BY-4.0` (Dataset Card) | 抽检 15 个上游 GitHub 仓库：`{"MIT": 4, "NOASSERTION/NONE": 8, "GPL-3.0": 2, "CC-BY-SA-4.0": 1}`。**上游授权状态不完整，存在再分发风险**——数据卡统一标 `CC-BY-4.0`，但无法据此自动确认各上游设计的再分发权限（`NOASSERTION/NONE` 表示 GitHub API 未识别出标准 SPDX 许可，不等同于已核实无许可）。 | **不可直接全量使用**，必须逐仓核验并建立白名单与署名清单 |
| `PCBench/PCBench` (PCBWorld D3 上游) | 2,365 份 `.kicad_pcb` 文件（约 1,182 个板目录，每目录含 `raw` 与 `processed`） | `MIT` (仓库壳) | 仓库内仅含 `.kicad_pcb`，**缺失 `.kicad_sch` 原理图**（有原理图的目录数：0）；仍应逐板核实原始硬件设计授权范围。本次抽样 24 份文件包含 **18 份 `processed` + 6 份 `raw`**，不可一概视为未处理原板。 | **仅可作纯布线基线/研究参考**，正式公开题库须补充原始许可证溯源 |
| `LGAI-Research/PCBWorld` | 代码+合成器+D3 索引（677 块） | 环境 `BSD-3-Clause` / 引擎 `GPLv3` / 模型权重 `EXAONE 1.2 NC` | 严格区分：环境与引擎使用和再分发须分别遵循 BSD-3-Clause 与 GPLv3；HF 权重为 **Non-Commercial (NC)**，本实验**未使用**。 | 环境与 D3 索引可参考；**不直接使用 NC 权重** |

## 2. 端到端数据漏斗与存活率 (End-to-End Survival Funnel)

| 漏斗阶段 | `open-schematics` (n=36) | `PCBench/PCBWorld` (n=24) | `PCBWorld Fixtures` (n=4) |
|---|---:|---:|---:|
| 0. 原始抽样 | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 1. 含 `.kicad_pcb` 文件 | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 2. KiCad 9.0.9 Headless 加载成功 | 36 (100.0%) | 24 (100.0%) | 4 (100.0%) |
| 3. 几何与范围有效 (≤8层, Edge.Cuts, ≥2网络) | 29 (80.6%) | 23 (95.8%) | 1 (25.0%) |
| 4. Specctra DSN 可导出 (传统布线器就绪) | **18 (50.0%)** | **22 (91.7%)** | **1 (25.0%)** |
| 5. 原板参考布线 KiCad 9 DRC 全绿 (0 err, 0 unconn) | **2 (5.6%)** | **5 (20.8%)** | 1 (25.0%) *(未布线夹具)* |

> **PCBWorld 全量 D3 历史漏斗对照**：`PCBench/PCBench` 原始约 1,182 块板 -> 经过 PCBWorld `convert_v9` + `drc_fix_v9` + `sort_prefix` 筛选后，最终存活进入 `d3.json` 共 **677 块（57.3%）**（Easy train=99/test D3-A=99, Medium train=286/test D3-B=10, Hard train=292/test D3-C=10）。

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
- **KiCad 胶水层确定性实测边界（修正过度声明）**：在 KiCad 9.0.9 headless 加载旧格式文件时，KiCad 会为缺失 UUID 的字段生成随机 UUID；经 `openpcb.kicad_runner.canonicalize_drc()` 剔除 UUID 并排序后，**在全部 15/15 自建验证夹具及 23/24 抽样 PCBench 板上实现哈希稳定**；但独立审核在 1/24 旧版 PCBench 板（`navelino_navelino/raw.kicad_pcb`）上复现出 KiCad 9.0.9 自身错误数在 37–38、短路数在 15–16 间抖动的上游非确定性（虽未导致通过状态翻转，但表明 UUID 规范化不能宣称对任意旧版第三方板 100% 确定性）。此外，`v0.2` 已修复 `run_kicad_drc` 在加载失败时可能复用旧 JSON 的缺陷。

## 5. 审计结论与对 OpenPCB v0 的直接约束

1. **不能直接把 `open-schematics` 或 `PCBench` 当现成题库**：抽样板在 KiCad 9.0.9 下直接 DRC 全绿率较低（`open-schematics`: 5.6%, `PCBench` 18 processed + 6 raw 混合抽样: 20.8%），且 `open-schematics` 存在明显的原理图-PCB 错配与上游授权状态不完整问题。
2. **可行路径**：应以「**白名单开源板逐板核权清洗 + 参数化受控真实电路母板（Canonical Suite）**」双轨并进，确保主榜题库具备清晰许可证、原理图/网表真值以及已知电气规格（电流、速率、叠层）。
3. **RSI 接口已落盘**：已将 5 条数据漏斗失败案例以结构化 JSONL 写入 `rsi/failure_pool.jsonl`（标注 `failure_origin="real_board_funnel"`, `candidate_status=PENDING_HUMAN_REVIEW`, `human_review_gate=REQUIRED`, `auto_promoted=false`）。
