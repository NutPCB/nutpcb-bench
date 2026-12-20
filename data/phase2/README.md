# 第二阶段选板台账

[恢复快照](recovery.json) 固定在 542877f。只记筛查事实，不进入成绩、历史样本数或 EFDP 分母。按 batch + project 将 boards 连接到 repositories，取得来源、提交和许可证线索。purpose 为项目功能和板名，非逐板功能验收。null 为未测或待复跑。面积为板框包围盒 mm²，网络为至少两个有效焊盘的网络，器件按封装计。初筛 IC 数使用源脚本位号启发式，可能含晶体管。原始设计不随仓库发布。

| 本机结果 | 恢复核对 |
|---|---|
| stage1_scan.json | awesome-kicad-projects 70 个项目，67 次克隆成功。按原筛选器标记，31 个有许可线索且存在同名 KiCad 板图和原理图，共 94 对。此处尚未核实许可适用范围。 |
| stage2a_input.json / stage2a_prescan.json | 输入和输出键集合相同。原脚本另识别 Glasgow 的 0BSD 文件，过滤开发版、重复版本和机械板等，预筛 65 块，载入 59 块，28–2827 焊盘，2/4/6/8 层。 |
| stage2b_judge.json | 55 条已完成。另 4 块是脚本明确跳过的 5XL-REV0、corne-chocolate、launch-iso、launch-lite-iso。 |
| stage2_extra.json | 扩展尝试 40 块，完成判定 23 块，17 块未完成。初始仓和扩展仓有重复来源，不能直接相加为独立项目数。 |
| strip_probe | 22 个目录均有剥线板和 DRC JSON，其中 11 份 violations 中无 error。此数仅表示剥线 DRC，未连接项单列。没有保存可验证的 manifest 比较结论，入选前单独复跑。 |

恢复时核对了成功克隆的 HEAD、成对文件存在性及脚本语法。artifact_sha256 和 strip_probes 中保存本机证据指纹。共 162 对路径含未进入预筛的条目，未筛路径不计入实测。license_hint 是自动初筛或扩展脚本的预填标签。特别是 LumenPnP 的 LICENSE 写明 CERN-OHL-W 而预填 S，目录覆盖也需复核。OreSat ADCS 的 README 与预填 GPL 不同。不得用预填值直接收录。

记录状态按最先发生的原因分类。clone_failed 为克隆失败，no_native_pair 无成对文件，license_unresolved 未确认授权，not_selected_by_filter 未进入预筛，load_failed 载入失败，skipped_variant 跳过版本，evaluation_incomplete 未完成判定，parity_errors 为原理图不一致。hard_fail_review 表示原板存在硬门槛失败，pending_strip_review 等待题面检查。两者均不代表已收录。

## 判定器待办

pico-12vrgb-hid-controller 的原始记录显示 KiCad 严格 DRC 零错误、原理图零差异、无小于 135° 的折角失败，但 L2_FAB_DRILL_TO_COPPER 失败。待复核安装孔 REF** 与铺铜开窗是否被外轮廓近似误判。原始结果文件未保存具体距离，暂不认定数值或修正判定。本阶段不修改判定器。
