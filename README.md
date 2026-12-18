# OpenPCB v0 — Physics-Grounded PCB Benchmark Feasibility Prototype

> **⚠️ 未密封预览声明 (UNSEALED PREVIEW · SMALL-SAMPLE & FIXTURE RESULTS)**
>
> 1. **本仓库（v0）为未密封预览版（`UNSEALED_PUBLIC_PREVIEW`）**，仅用于本地容器化可行性验证与架构占位，**不包含任何密钥、API Token 或隐藏测试集**，当前处于私有研发状态。
> 2. **报告与静态榜单中的所有数字均来自小样本抽样与受控夹具实验（Small-Sample & Fixture Results）**：
>    - 数据漏斗审计：`bshada/open-schematics` 抽样 `n=36`、`PCBench/PCBWorld` 抽样 `n=24`、`PCBWorld` 夹具 `n=4`；
>    - 传统布线器天花板：分层抽样 `n=9` 块板（60s 单板预算）；
>    - 电气判定器验证：受控已知好板 `n=5` + 人工注入变异 `n=11`；
>    - Signature Track（反事实物理变体）：1 套 4 层基准母板 × 5 组受控物理条件；
>    - **上述数字仅证明判定器、漏斗与反事实物理评测机制可行，不代表大规模公开榜最终统计结论。**
> 3. **成本采用冻结 BOM 快照**（[data/frozen_bom_snapshot_v0.json](data/frozen_bom_snapshot_v0.json)），严禁实时价格计分；主榜严格限制 `≤ 8` 层板；零 API Token 消耗。

---

## 项目结构与架构

- **Canonical Baseline Suite**：连通性、容器化 KiCad `9.0.9` DRC、电气正确性、冻结 BOM 成本、布线时延与隔离重跑规范。
- **Signature Track（v0 选定）**：**Counterfactual Physics Variants**（同一原理图/网表/布局下扰动叠层厚度、参考平面分割、工作电流与信号边沿速率/3W 串扰），与独立审计层 EFDP 联动，证明纯 DRC=0 的几何布线器在物理条件下大面积失效。
- **Meta-Benchmark 独立审计层**：**EFDP** (`P(Electrical Fail | DRC Pass)`) 独立于主榜计分；主榜统一报联合通过率（缺电气规格时显式报 `[lower, upper]` 区间）。
- **Showcase Track（只传播、不进主榜计分）**：**迷宫电流 PCB**（80×80 mm 双层可打板原型，含双测试点锚定迷宫墙、短路/断路变异检验与 20 份 Gerber/钻孔打包）。
- **Bench RSI v0 接口**：全量落盘 `task_version`、`judge_version`、[rsi/task_registry.json](rsi/task_registry.json)、[rsi/judge_audit_log.json](rsi/judge_audit_log.json) 与 [rsi/failure_pool.jsonl](rsi/failure_pool.jsonl)；**硬锁 `auto_closed_loop = false`、`human_review_gate = REQUIRED`**（v0 只埋接口，不做自动闭环）。

---

## 交付清单索引

| 交付项 | 报告 / 产物 | 原始结果 JSON | 复现脚本 |
|---|---|---|---|
| D1 数据漏斗审计 | [reports/01_data_funnel_audit.md](reports/01_data_funnel_audit.md) | [results/01_data_funnel_audit.json](results/01_data_funnel_audit.json) | `scripts/01_data_funnel_audit.py` |
| D2 传统布线器天花板 | [reports/02_router_ceiling.md](reports/02_router_ceiling.md) | [results/02_router_ceiling.json](results/02_router_ceiling.json) | `scripts/02_router_ceiling.py` |
| D3 电气判定器 v0 | [reports/03_electrical_judge_v0.md](reports/03_electrical_judge_v0.md) | [results/03_judge_validation.json](results/03_judge_validation.json) | `scripts/03_judge_validation.py` |
| D4 Signature 反事实物理 | [reports/04_signature_track.md](reports/04_signature_track.md) | [results/04_signature_counterfactual.json](results/04_signature_counterfactual.json) | `scripts/04_signature_counterfactual.py` |
| D5 迷宫电流 Showcase | [reports/05_showcase_maze.md](reports/05_showcase_maze.md) · [Gerber ZIP](data/showcase_maze/maze_current_gerbers.zip) | [results/05_showcase_maze.json](results/05_showcase_maze.json) | `scripts/05_showcase_maze.py` |
| D6 静态榜单占坑版 | [docs/index.html](docs/index.html) | [docs/data.json](docs/data.json) | `scripts/06_build_leaderboard.py` |
| D7 一页决策总结 | [reports/07_executive_summary.md](reports/07_executive_summary.md) | — | — |

---

## 本地复现环境准备

原始第三方抽样板（`data/samples/`）与下载的二进制工具（`tools/freerouting/`）已由 `.gitignore` 排除，避免大文件与第三方混合许可证污染仓库。本地完整重跑步骤：

```bash
# 1. Python 3.12 环境
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .

# 2. 拉取固定版本 KiCad 容器镜像 (KiCad 9.0.9)
docker pull --platform linux/amd64 kicad/kicad:9.0

# 3. 下载 Freerouting CLI v2.6.0 到 tools/freerouting/freerouting-cli
# https://github.com/freerouting/freerouting/releases/tag/v2.6.0

# 4. 顺序执行评测与红线验收
.venv/bin/python scripts/01_data_funnel_audit.py
.venv/bin/python scripts/02_router_ceiling.py
.venv/bin/python scripts/03_judge_validation.py
.venv/bin/python scripts/04_signature_counterfactual.py
.venv/bin/python scripts/05_showcase_maze.py
.venv/bin/python scripts/06_build_leaderboard.py
.venv/bin/python tests/test_determinism_and_redlines.py
```
