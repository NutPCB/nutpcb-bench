# 向 NutPCB 贡献布线题 · Propose a routing task

**交板、约束和检查点即可。** 请把下面的模板复制到 GitHub Issue 或 PR 描述中。提供可公开核验的上游链接和固定版本，第三方原板请留在上游。维护者负责审核、转换、剥线、制作双语题卡和复测。提交模型成绩请看[提交规则](SUBMISSIONS.md)。

## 可复制模板

~~~text
题名与用途 / Title and purpose
- 板名、功能、典型使用场景
- 推荐署名、原作者和许可证文件链接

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

[双语题卡数据](docs/data/task-cards.json)与导出的 `task.json.task_card` 共用四个字段。数值下限由现有题面契约核对，完整规则见导出文件中的 `rules`、`strict_drc_rules` 和项目文件。已有旧题包时，请用新的工作目录导出。

| 字段 | 用途 |
| --- | --- |
| `constraints` | 固定项、零错误要求、工艺与项目合并后的尺寸下限、原理图页数和规则文件 |
| `check_focus` | 本题应重点检查的连通性与几何问题 |
| `selection_reason` | 题库为何需要这类设计 |
| `difficulty_basis` | 分档、规模、初始未连接数及实际布线难点 |

## English

Copy the template into a GitHub issue or PR. English or Chinese is enough. Link the upstream board at a fixed commit, all schematic sheets, project and rule files, and the licence and credit line. Keep third-party boards upstream. State the design tool, fixed geometry, constraints with units and sources, and the relevant nets or pins. For each checkpoint, describe the failure, how to observe it and the expected result. Explain what the design adds and what makes it challenging. Mark unknowns explicitly.

Maintainers review rights and duplicates, handle conversion, check schematic parity, regenerate the stripped task, verify the hashes and prepare the bilingual card. Suggested checks do not change the judge. Acceptance does not automatically place a board in the ranked set.
