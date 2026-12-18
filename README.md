# OpenPCB v0.2.1 — Physics-Grounded PCB Benchmark Feasibility Prototype

> **⚠️ 未密封预览声明 (UNSEALED PREVIEW · SMALL-SAMPLE & FIXTURE RESULTS)**
>
> 1. **本仓库（v0.2）为私有研发中的未密封预览版（`UNSEALED_PUBLIC_PREVIEW`）**，仅用于本地容器化可行性验证与机制展示，**不包含任何密钥、API Token 或隐藏测试集**。
> 2. **所有数字均为小样本抽样与受控夹具结果（Small-Sample & Fixture Pilot Results）**：
>    - 数据漏斗审计：`bshada/open-schematics` 抽样 `n=36`、`PCBench/PCBWorld` 抽样 `n=24`（18 `processed` + 6 `raw`）、`PCBWorld` 夹具 `n=4`；
>    - 传统布线器天花板：分层抽样 `n=9`（不足以确定大规模真实板能力上限）；
>    - 电气判定器冒烟与对抗验证：正向电气夹具 `n=4`（0/4 对应单侧 95% Clopper-Pearson 上界 ≈ 52.7%，**非**统计意义上的 FPR < 5% 证明）+ 未标注区间夹具 `n=1` + 变异与对抗回归 `n=13`；
>    - Signature Track（反事实物理变体）：1 套 4 层基准母板 × 5 组同规格（`1.0 oz`）反事实夹具（含纯单变量扰动 CF3/CF4 与复合规格/机制激活 CF1/CF2；机制验证，非普适统计结论）。
> 3. **成本采用冻结 BOM 快照**（[data/frozen_bom_snapshot_v0.json](data/frozen_bom_snapshot_v0.json)），严禁实时价格计分；主榜严格限制 `≤ 8` 层板；零 API Token 消耗。
> 4. **授权说明**：本仓库原创代码、报告与自建夹具采用根 [LICENSE](LICENSE)（MIT）；外部工具与第三方数据集来源与授权详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)（原始第三方板文件未提交入仓）。

---

## 项目架构与 v0.2 核心修复

- **四层门禁独立报告**（`electrical-judge-v0.2.0`）：原始 KiCad 9.0.9 DRC、L1 完整性（不可变参考网表一致性 `L1_REF_NETLIST_TAMPERED`、真闭合 `Edge.Cuts`、`≤ 8` 层、独立拓扑）、L2 工艺底线、L3 电气代理（Fail-Closed、IPC-2221 载流代理、KCL 节点电导压降、`unary_union` 分段不变参考平面回流、焊盘级去耦、边沿速率 `L_sat` 串扰代理）、L4 实物抽检接口（v0 未执行硬件测试）。
- **Signature Track（Counterfactual Physics Variants）**：全选手严格共用同一不可变 `spec.json` 与 `ref_manifest.json`；CF0 为低应力基准（Naive 与 Freerouting 均通过），CF3（电流 0.4 A → 4 A @ 1.0 oz）与 CF4（边沿 50 ns → 0.5 ns，不叠加 Z0）为纯单变量扰动，CF1（叠层 H + 启用 50 Ω 规格）与 CF2（参考平面分割 + 启用 1 ns 回流规格，不叠加 Z0）为复合机制激活。
- **Meta-Benchmark 独立审计层**：EFDP (`P(Electrical Fail | Hard Gates Pass)`) 独立审计，不进主榜计分；主榜统一报联合通过率（缺电气规格报 `[lower, upper]` 区间）。
- **Showcase Track（只传播、不进主榜计分）**：**迷宫电流 PCB**（80×80 mm 双层待实物验证制造原型，标准 `2.54 mm` J1 孔距、双测试点锚定迷宫墙、短路/断路变异检验与 20 份 Gerber/钻孔打包）。
- **Bench RSI v0 接口**：全量落盘 `task_version`、`judge_version`、`failure_origin`（区分真实板与夹具失败），**硬锁 `auto_closed_loop = false`、`human_review_gate = REQUIRED`**。

---

## 交付清单索引

| 交付项 | 报告 / 产物 | 原始结果 JSON | 复现脚本 |
|---|---|---|---|
| D1 数据漏斗审计 | [reports/01_data_funnel_audit.md](reports/01_data_funnel_audit.md) | [results/01_data_funnel_audit.json](results/01_data_funnel_audit.json) | `scripts/01_data_funnel_audit.py` |
| D2 传统布线器天花板 | [reports/02_router_ceiling.md](reports/02_router_ceiling.md) | [results/02_router_ceiling.json](results/02_router_ceiling.json) | `scripts/02_router_ceiling.py` |
| D3 电气判定器 v0.2 | [reports/03_electrical_judge_v0.md](reports/03_electrical_judge_v0.md) | [results/03_judge_validation.json](results/03_judge_validation.json) | `scripts/03_judge_validation.py` |
| D4 Signature 反事实物理 | [reports/04_signature_track.md](reports/04_signature_track.md) | [results/04_signature_counterfactual.json](results/04_signature_counterfactual.json) | `scripts/04_signature_counterfactual.py` |
| D5 迷宫电流 Showcase | [reports/05_showcase_maze.md](reports/05_showcase_maze.md) · [Gerber ZIP](data/showcase_maze/maze_current_gerbers.zip) | [results/05_showcase_maze.json](results/05_showcase_maze.json) | `scripts/05_showcase_maze.py` |
| D6 静态榜单占坑版 | [docs/index.html](docs/index.html) | [docs/data.json](docs/data.json) | `scripts/06_build_leaderboard.py` |
| D7 一页决策总结 | [reports/07_executive_summary.md](reports/07_executive_summary.md) | — | — |

---

## 干净环境本地复现

```bash
# 1. Python 3.12 环境与锁定依赖
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
uv pip install --python .venv/bin/python --no-deps -e .

# 2. 拉取固定 SHA-256 digest 的 KiCad 9.0.9 容器镜像
docker pull --platform linux/amd64 kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729

# 3. 如需重跑布线器，下载 Freerouting CLI v2.6.0 到 tools/freerouting/freerouting-cli
# https://github.com/freerouting/freerouting/releases/tag/v2.6.0

# 4. 运行验证与在线对抗回归测试
.venv/bin/python scripts/03_judge_validation.py
.venv/bin/python scripts/04_signature_counterfactual.py
.venv/bin/python scripts/05_showcase_maze.py
.venv/bin/python scripts/06_build_leaderboard.py
.venv/bin/python tests/test_determinism_and_redlines.py
```
