# 阶段二 · 固定布局布线题

[双语题目清单与文件指纹](../../docs/data/routing-tasks.json) · [项目署名和许可](../../THIRD_PARTY_NOTICES.md#phase-two-public-routing-tasks) · [逐板筛选](selection.json) · [校准原始记录](calibration.json)

新收 9 道公开题，每档 3 道。固定器件、网络、板框、禁布区与工艺档位，重做布线。所有选手成绩均为 **— / 待打榜**。原板、选板实验和校准都不进入任何历史榜单或 EFDP 分母。已排除三块历史参考板和[早期题源试点](../source_pilot/tasks.json)中的已有题。

## 生成与复核

在仓库根目录完成 [Python 环境与 KiCad 9.0.9 镜像准备](../../README.md#quick-start)，需要 Git 和可运行 linux/amd64 的 Docker。初次拉取需要网络。默认只在本地生成题面，不调用模型。示例命令如下。

```bash
.venv/bin/python scripts/09_routing_tasks.py drum-io
.venv/bin/python scripts/09_routing_tasks.py
OPENPCB_ROUTING_WORK=data/samples/phase2 .venv/bin/python -m unittest discover -s tests -v
node tests/test_routing_tasks.mjs
.venv/bin/python -m openpcb.routers --fetch-freerouting
.venv/bin/python scripts/09_routing_tasks.py --calibrate
```

- [脚本](../../scripts/09_routing_tasks.py)按提交从 Git 对象库读取已列出的板、原理图、工程、自定义规则和许可文件，逐个比对 SHA-256。校验的是固定内容，不验证作者身份。不会执行上游脚本。仓库不分发第三方原板、剥线板或布线输出。
- 在临时目录内提取原板 reference manifest，以 UTF-8、键排序、无额外空格的 JSON 锁定哈希。使用仓库固定镜像去掉走线、弧、过孔、非规则区域与板级铜层绘图，保留焊盘与器件本身。旧格式导入时仅规范化新生成且未被其他对象引用的独立 UUID 声明，遇到歧义中止。重新载入，检查无布线残留、原始 manifest 完全相同、文件哈希和初始未连接数一致。
- 输出目录为 `data/samples/phase2/<id>/<stripped_sha256>/`，含题面、配套工程与 `reference.json`。可通过 `--work` 指定其他本地目录。不要将本地缓存或衍生设计提交到本仓。每次运行输出一行 JSON 对应一道题，含本地路径。入选题的测试各独立剥线两次并拒绝篡改的源文件指纹。
- 题面允许预期的未连接失败，其余固定几何硬门槛和严格 DRC 错误均须为零。原板及题面均启用 schematic parity，要求错误数为零。原板 VPP、Pico、电子鼓分别有 4、1、1 条 parity 警告，其余为零。原板是参考设计，不保证符合统一工艺约束，也没有验证实物功能。

## 原板与难度校准

按焊盘数分档，入门 ≤80，中档 81–200，挑战 >200。网络只数至少两个焊盘的非零网络，器件按封装计。密度按板框包围盒 cm² 计算，IC 用 U 或 IC 后接数字的位号数近似，不等于物理芯片总数。各题功能和难度理由见双语清单。所有题都是双层板，层数相同不能用来解释本组梯度。太阳光模拟器传感板用 fine，其他用 economy。

原板 L1 全部通过。L2 有 4 道通过，VPP 热焊盘连接不足，Pico 孔铜间距不足，另 3 道有小于 135° 的折角。全部 **L3 未判定 · L4 未执行**，没有给这些板添加电气规格。下表仅 L2 列来自原板，右侧是剥线后单次校准。

| 题目 | 焊盘 / 网络 / 器件 / U或IC | 原板 L2 | 未连接 前→后 | 原始 DRC 错误 | 硬门槛 | 线长 mm | 过孔 | 布线秒 |
|---|---:|---|---:|---:|---|---:|---:|---:|
| 温湿度显示器 | 32 / 8 / 4 / 0 | PASS | 16→0 | 0 | FAIL | 222.059 | 0 | 2.558 |
| 太阳光模拟器传感板 | 38 / 9 / 18 / 1 | PASS | 29→0 | 0 | FAIL | 239.832 | 2 | 2.749 |
| 编程电压发生器 | 73 / 19 / 23 / 0 | FAIL | 53→0 | 0 | FAIL | 413.302 | 4 | 2.746 |
| SOP 闪存转接板 | 86 / 13 / 10 / 0 | PASS | 53→0 | 0 | FAIL | 590.590 | 4 | 3.436 |
| 四路灯带控制器 | 163 / 47 / 20 / 2 | FAIL | 59→0 | 0 | FAIL | 759.906 | 12 | 2.100 |
| 通用控制器 | 167 / 25 / 31 / 3 | FAIL | 82→0 | 0 | FAIL | 1700.762 | 30 | 4.264 |
| 九路电源监控板 | 241 / 61 / 69 / 5 | FAIL | 159→0 | 1 | FAIL | 2267.806 | 17 | 3.704 |
| 电子鼓采集板 | 277 / 61 / 106 / 7 | PASS | 208→0 | 0 | FAIL | 1863.609 | 8 | 7.117 |
| 双路压力控制板 | 388 / 84 / 129 / 16 | FAIL | 260→0 | 301 | FAIL | 2611.736 | 51 | 15.063 |

仅用 Freerouting 2.6.0，macOS arm64，二进制 SHA-256 见逐板记录。每板 45 秒、最多 15 轮、1 线程。计时只含路由进程，不含 Docker、DSN 导出、SES 导入或复判。计时受本机负载影响。还原工程同名文件后独立复判，线长累计两面走线及弧长，不计过孔垂直距离。连通率定义为 1 − 剩余未连接数 / 初始未连接数，度量 KiCad 未连接项消除比例，不是逐网通过率。无产物的指标留空。

每档只有三例。初始未连接数中位数为 29、59、208，线长中位数为 239.832、759.906、2267.806 mm，过孔中位数为 2、12、17，布线中位耗时为 2.746、3.436、7.117 秒。选板时比较了替代板，最终保留不同功能、无历史重复的组合。三档的布线工作量有区分，单题存在交叠。全部消除未连接，原始 DRC 分档通过 3/3、3/3、1/3，硬门槛合计 0/9，均触发折角规则。不能据此认定硬门槛通过率有梯度、题目无解或其他布线器会有相同表现。

## 接续筛选

[接续台账](selection.json)按仓库、提交和板路径记录。已有克隆中选 25 个路径复核或补查。另查 82 个公开项目，67 个含同名 KiCad 文件对，共 79 对，按功能和规模等选取 53 对实测。未选路径只列来源，不计实测。两批共 78 个路径、76 个不同的 PCB 文件哈希，其中 3 个项目提供同一空板模板。与下方历史漏斗有交集，不能按两轮数字相加。未入选板的功能和许可只作候选线索。

| 接续步骤 | 数量与原因 |
|---|---|
| 剥线及原理图检查 | 78 次尝试，70 次得到结果。8 次未完成，保留待复跑，其中 7 份板文件和另 1 份原理图的版本字段为 2026 年格式。39 次有固定 DRC 错误，另 6 次有 parity 错误。 |
| 剩余 25 个路径 | 3 个提前排除，分别为同系列 SOP 新版、授权覆盖未确认的限位板和夹层转接板。22 个比较 manifest，其中 2 个不一致。 |
| 余下 20 个 manifest 相同的路径 | 5 个仍有固定硬门槛失败，2 个 LumenPnP 设计缺少明确覆盖当前目录的许可，Tokay Lite 为已有题。另 3 个备选为同系列 WSON 转接板、存在悬空线的电源板和依赖外接控制器件及示例固件的闪灯板。收录 9 个。按首个原因计数，其他问题见逐板记录。 |

指定的 Pico、VPP、LumenPnP FTP、Tokay Lite、LumenPnP 主板均重新剥线，manifest 一致，固定 KiCad DRC 和 parity 均为零错误。LumenPnP 主板还触发最小环宽限制。Tokay Lite 的 45 秒超时只记在排除记录中。

## 原始筛选恢复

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

Pico 12V RGB HID，见 [pico-rgb 原板指纹及门禁](../../docs/data/routing-tasks.json)。KiCad 9.0.9 严格 DRC 零错误，原理图零错误、1 条警告，无小于 135° 的折角失败。electrical-judge-v0.3.3 的 L1 通过，L2 仅 L2_FAB_DRILL_TO_COPPER 失败。REF** 安装孔中心 (157.7975, 76.2) mm，直径 3.2 mm，B.Cu 的 GND 铜距 0.1275 mm，小于 economy 0.20 mm。

复核方法为对原板运行 inspect_board_pcbnew，取 GND 的填充多边形，通过 [判定器的 _zone_geometry](../../openpcb/judge.py) 计算孔心到铜的距离，再减孔半径。该板读取到 1 个填充多边形、6936 个外环顶点，距离为 1.72746006 − 1.6 ≈ 0.12746 mm。单用外轮廓时孔心到铜的距离反而是 0。该样本不支持「只用外轮廓导致误筛」的解释。工程 min_hole_clearance 为 0.127 mm，与基准工艺限值不同。后续可独立核对工艺口径和开窗几何，当前保留判定结果，未修改判定器。
