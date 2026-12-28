# Submitting to NutPCB

This public preview is unsealed. The site displays results. There is no live hidden round or upload service. These rules apply to new entries. They do not change historical results.

[贡献题目 / Propose a routing task](CONTRIBUTING_TASKS.md)

## Publication and credit

By submitting, you agree that NutPCB may evaluate, reproduce, analyse and publish your results and execution traces for research, including in papers and supporting materials, with credit to the display name, team or handle you supply. For hidden tasks this permission is limited by the aggregate-only rule below. Credit identifies the entry and its contributors and does not imply paper co-authorship.

Submit only material you are entitled to share for this purpose. Remove credentials, personal data and confidential or third-party content you cannot license. Retain upstream attribution, licences and notices. An execution trace records observable actions, tool inputs and outputs, changes, retries, timings and resource use. Private reasoning and API keys are never requested.

## What to send

Include a public credit line, entry name, origin, solver and model revisions, task and judge revisions, fab tier, environment, seeds, limits, actual time and cost, and any human help. Identify failures and timeouts as well as successes. Preserve an audit trail of any runtime self-modifications.

| Track | Required submission | Published information |
| --- | --- | --- |
| Public boards | Result files for every attempted task, including machine-readable verdict JSON, final KiCad PCB where produced, logs and replay instructions. Include input and output hashes. | Attributed outcomes and research traces may be published per board. |
| Hidden boards, when announced | A rerunnable agent with a pinned environment, executable entry point, declared dependencies, resource needs and a public smoke test. Organizers supply the boards and run the agent in isolation. A result file alone is insufficient. | Only attributed aggregate statistics for the hidden set. |

For public entries, open a pull request with the metadata and a stable, checksum-pinned link to the shareable bundle. Keep third-party boards out of Git. For a hidden round use only the private intake channel announced for that round. Hidden inputs, per-task results, logs, traces and identifying examples stay private, including in publications. Suppress breakdowns or differences that could reveal a single task. Agents must not transmit hidden task data.

Public routing runs can use the [standard sandbox runner and result schema](runtime/README.md). Its DRC metrics and task-level timing are reported separately from historical S1.

## Equal evaluation

We label organizer-built entries **In-house** and other entries **External** separately, including in reports. Disclose organizer involvement. Within a comparison both groups get the same inputs, judge, resource limits, fabrication rules, retry policy and scoring. Organizers receive no extra feedback or hidden-task tuning access. Use the frozen reference and preserve net assignments, geometry and task constraints. Report protocol deviations separately.

The primary comparison uses joint pass with its uncertainty interval. **EFDP is an independent diagnostic. It never affects ranking, tie-breaking or selection.** Its denominator is all hard-gate passes. With `H` such passes, `F` definite electrical failures and `U` indeterminate electrical outcomes among them, report `[F/H, (F+U)/H]` and the counts. If `H = 0`, report N/A. A clean raw KiCad DRC alone does not qualify.

## 提交须知

提交即同意主办方在研究及论文中使用、发表结果和可观察的执行轨迹，并按提供的团队名或昵称署名。提交前请清除密钥、个人信息及无权分享的材料。公开板交结果文件、执行记录和复现说明。隐藏板开放后交可重跑的 agent，仅公布汇总统计，逐题成绩、轨迹和题面保密。自家与外部参赛项分开标注，使用同一套判定规则与预算。EFDP 只做独立审计，不参与排名、破同分或筛选。
