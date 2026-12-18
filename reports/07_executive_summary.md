# Deliverable 7: OpenPCB v0.2.1 一页可行性总结 (Re-Audit Remediated)

- **决策建议**:
  - 继续内部研发 & 建设反事实物理赛道：**GO**
  - 当前私有仓待复审后作为**未密封研究预览（Unsealed Research Preview）**发布：**CONDITIONAL GO（保持私有待确认）**
  - 作为大规模正式科学 Benchmark 或公开竞争性排行榜：**NO-GO（样本量与外部物理校准尚不足）**
- **版本与环境**: `openpcb-v0.2.1-preview` | `electrical-judge-v0.2.1` | `kicad/kicad@sha256:e638b79b...` (`9.0.9`) | `Freerouting v2.6.0` | `kicad-tools v0.30.0` | **API 花费: \$0 / 0 tokens**

---

## 1. 两轮独立审核（dbc2471 → e694c9c → v0.2.1）完整整改闭环

| 审核项 | 问题摘要 | v0.2.1 整改与 Live 复验结果 |
|---|---|---|
| **🔴 P0-1~P0-4 (初审)** | CF3 2oz 不公平、删网绕过、115 等分绕过、主路径旧 DRC 复用 | 复审 `e694c9c` 全部 4 项反例通过独立实测 ✅ |
| **🔴 P0-R1 (复审)** | D1 批处理、`run_freerouting`、`run_kct_router` 仍可复用旧输出 | 全部路径执行前强制删除旧 `.dsn`/`.ses`/`.kicad_pcb`/`.drc.json`/`.net.xml` 并严格校验返回码与非空新产物；新增 `run_kct_router` 与 `run_freerouting` 损坏板旧输出 Live 对抗回归并全部通过。 |
| **🟠 P1-R1 (复审)** | CF2/CF4 混入 `50 Ω` 阻抗约束导致 Freerouting 因果归因混淆 | 移除 CF2 与 CF4 中混杂的 `50 Ω` 约束，明确区分：**CF3（电流 0.4→4A @ 1oz）与 CF4（边沿 50→0.5ns）为纯单变量扰动**，**CF1（H+Z0）与 CF2（平面分割+1ns 回流）为复合机制激活**。去混淆后：Oracle **5/5 (0% EFDP)**、Freerouting **2/5 (CF0+CF4 通过，CF1/2/3 失败，60% EFDP)**、Naive **1/5 (80% EFDP)**。 |
| **🟠 P1-R2 (复审)** | D2 传统布线器赛道未接入 `reference_manifest` 防删网校验 | `scripts/02_router_ceiling.py` 现已全板提取并传入不可变 `reference_manifest`，并新增 D2 无电气规格模式下的删网 Live 回归测试（确认 L1 拦截，不再虚增硬门禁与联合通过率上界）。 |
| **🟠 P1-R3 (复审)** | D1/D2 报告生成脚本仍含旧措辞与版本漂移 | 同步更新 `01_data_funnel_audit.py` 与 `02_router_ceiling.py` 模板（彻底清除“许可证清洗”“57.4%”“100% 确定性复现”“毫无差异化价值”），重跑 D2 与 D4 统一至 `v0.2.1-preview`，D1 明确标明数据采集版本 `v0.1.0` 与脚本/报告修订版本 `v0.2.1-preview`，并加静态防回归测试。 |
| **🟠 P1-1~P1-5 & P2-1** | 统计上界、L3 模型命名/KCL/焊盘去耦、MIT LICENSE、第三方声明、干净安装与锁文件、迷宫 J1 2.54mm 孔距 | 已全部落盘并通过复审验收 ✅（`0/4` 正向夹具 95% Clopper-Pearson 上界 52.7%，明确限定为小样本机制验证）。 |

---

## 2. 诚实边界与公开前最后人工确认项

1. **边界声明**：`n=4` 正向夹具尚未在统计意义上证明 FPR < 5%；`n=9` 真实板不足以确定传统布线器全局上限；反事实赛道当前为 1 套母板 × 5 组变体；L3 为 2D/2.5D 物理代理，尚未经 3D EM 或 L4 实物打样校准；1/24 旧版 PCBench 板（`navelino_navelino/raw.kicad_pcb`）存在 KiCad 9.0.9 上游 DRC 抖动。
2. **个人隐私确认**：当前私有仓 Git 历史仍使用本机配置的个人邮箱；若决定转公开，建议在公开前确认是否保留或改写为 GitHub `noreply` 邮箱。
