# 向 NutPCB 贡献布线题 · Propose a routing task

**交板、约束和检查点即可。** 公开题请把下面的模板复制到 GitHub Issue 或 PR 描述中。提供可公开核验的上游链接和固定版本，第三方原板请留在上游。维护者负责审核、转换、剥线、制作双语题卡和复测。提交模型成绩请看[提交规则](SUBMISSIONS.md)。

## 投稿前先确认

- **内部板或公司板**须先取得权利方书面授权，确认可交付的文件、制题与评测用途、公开范围及署名方式。投稿前清除客户和项目标识、敏感丝印、图签、路径、凭据、个人信息和未获授权的库。检查原理图、PCB、项目文件和历史记录，脱敏后复核网络、几何和约束。授权范围不明时请勿上传。
- **隐藏题**目前没有开放投稿渠道。开放后请仅通过当轮公告指定的私密渠道提交，授权和脱敏要求同样适用。请勿在公开 Issue、PR、分支或网盘链接中透露板名、文件、截图或题目细节。参见[提交规则](SUBMISSIONS.md)。

## 可复制模板

~~~text
题名与用途 / Title and purpose
- 板名、功能、典型使用场景
- 推荐署名、原作者和许可证文件链接
- 内部板或公司板请说明授权范围、脱敏和复核情况，不公开授权原件或敏感信息

板与来源 / Board and source
- 公开仓库、完整 commit、板文件相对路径
- 原理图、所有子页、项目文件、自定义规则和必要库的路径
- 设计工具与版本、层数、已知原板问题
- 若需转换，注明原格式和可用的导出文件

约束清单 / Constraints
- 固定的板框、器件、焊盘、网络、禁布区、叠层和必须保留的区域
- 建议工艺档位及来源。线宽、间距、孔径、环宽、过孔外径等请附单位
- 受影响的网络、引脚、层、例外，以及对应的项目规则或文档位置

重点检查 / Check focus
- 每个检查点写清对象、可能的错误、观察方法和预期结果
- 区分可自动验证的硬要求与希望研究的电气行为
- 若有实测结果，注明工具版本、命令与证据链接

选题理由 / Selection reason
- 这块板能暴露什么问题？它与已有题目的差异在哪里？

难度依据 / Difficulty basis
- 已知的焊盘数、网络数、器件数、层数及主要布线瓶颈
- 可建议档位，说明依据。未知项写“待核实”
~~~

请仅提交有权公开分享的资料，删除凭据和私人信息。可以只写中文或英文。无需自行剥线、提供模型解答或改动榜单。

## 审核与制题

1. 核对原作者、许可、固定来源、文件完整性及是否重复。需要转换的设计先核对网络、几何与规则能否保留。
2. 用固定的 KiCad 环境检查原板及原理图，记录问题。剥线后复核固定设计、残留布线、初始未连接数和可重复生成的摘要。
3. 按焊盘数初分档，入门 ≤80，中档 81–200，挑战 >200。补充网络、器件、层数和局部通道的实际难点。题卡中的检查重点用于说明题目，只有正式判定器定义的规则参与过检。
4. 核对题卡与项目、工艺、原理图和自定义规则。收录及分组由维护者复核决定，投稿不自动进入九题主榜。

## Solver 能看到什么

**Solver 可以读取题包中的 `task.json`。** 其中的 `task_card` 只交付约束和检查重点。请把这两项当作公开给解题者的提示，勿写入参考解法、隐藏检查点或答案。题卡不会追加到 `prompt` 或 `instruction` 中。公开题的[网站题卡](docs/data/task-cards.json)展示全部四项。

| 字段 | 用途 | 交付范围 |
| --- | --- | --- |
| `constraints` | 固定项、零错误要求、工艺与项目合并后的尺寸下限、原理图页数和规则文件 | 网站及 solver 的 `task.json` |
| `check_focus` | 本题应重点检查的连通性与几何问题 | 网站及 solver 的 `task.json` |
| `selection_reason` | 题库为何需要这类设计 | 仅网站展示 |
| `difficulty_basis` | 分档、规模、初始未连接数及实际布线难点 | 仅网站展示 |

数值下限由现有题面契约核对，完整规则见导出文件中的 `rules`、`strict_drc_rules` 和项目文件。旧题包可能仍包含四项，请在新工作目录重新导出。

## English

For public tasks, copy the template into a GitHub issue or PR. English or Chinese is enough. Link the upstream board at a fixed commit, all schematic sheets, project and rule files, and the licence and credit line. Keep third-party boards upstream. State the design tool, fixed geometry, constraints with units and sources, and the relevant nets or pins. For each checkpoint, describe the failure, how to observe it and the expected result. Explain what the design adds and what makes it challenging. Mark unknowns explicitly.

Maintainers review rights and duplicates, handle conversion, check schematic parity, regenerate the stripped task, verify the hashes and prepare the bilingual card. Suggested checks do not change the judge. Acceptance does not automatically place a board in the ranked set.

Internal or company boards require written permission from the rights holder covering the files, task preparation, evaluation, disclosure and attribution. Describe the scope and redaction checks without publishing confidential approvals. Remove identifying information, sensitive markings, secrets, local paths and unlicensed assets from all files and shared history. Recheck connectivity, geometry and constraints after redaction.

Hidden task proposals are currently closed. Once intake opens, use only the private channel announced for that round. The same authorization and redaction rules apply. Keep identifiers, files and screenshots out of public issues, PRs, branches and shared links.

Solvers can read `task.json`. Its `task_card` contains only `constraints` and `check_focus`. Keep solutions and hidden checks out of both. The public catalog also displays `selection_reason` and `difficulty_basis`. Neither is exported. The card does not change `prompt` or `instruction`. Rebuild older bundles in a fresh directory.
