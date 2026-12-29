# Neon 与 M4 的 18 份布线提交独立重判

> Local experimental run · KiCad 10.0.8 · No external autorouter · Custom routing scripts · Manual termination disclosed

**板级质量在格式兼容复验中复现。** Gemini-4-Neon 通过 9/9，MiniMax-M4 通过 8/9。两种转换路径各检查 18 份板，过检、DRC 错误数、未连接、线长、过孔、Craft 与 S2 均与附件逐题一致。两组使用同一套九题。

**原件直接判分受阻，正式榜单 NO-GO。** 18 份原件均未通过 KiCad 9.0.9 载入，未生成可用的官方成绩。下文数字只描述兼容复验。原实验使用本机 KiCad 10.0.8，且 M4 的 pressure-control 超出单题 3,600 秒上限并由人工中止。两组都不进入正式榜单、排名或历史分母。

## 原件与判分环境

- 附件 `nutpcb_m4_vs_neon_boards_and_logs_20261226.zip` 的 SHA-256 为 `5776624c87d1767c6d27838a3bc82911fa64c01f727568fe8fadd70d55c0ba7a`。ZIP 成员 CRC 检查通过。按模型和题号配对，18/18 份原件的 SHA-256 与 `meta/summary.json` 中的 `candidate_sha256` 相同。`meta/scores.jsonl` 与该汇总的逐题记录一致。哈希只确认包内一致性。
- 附件声明的基线为 [276d501](https://github.com/NutPCB/nutpcb-bench/tree/276d501)，使用本机接口适配和完整子图。复验固定在 [2b2f4fe](https://github.com/NutPCB/nutpcb-bench/tree/2b2f4fe)。两个提交之间[九题目录](../docs/data/routing-tasks.json)和 [S2 契约](../specs/s2-shadow-v1/)无改动。
- 从冻结上游 Git 对象重建题面，核对输入文件、参考清单和剥线摘要。使用 [官方判分镜像](../runtime/Dockerfile.judge)，Linux amd64、KiCad 9.0.9、`electrical-judge-v0.4.1`，每份板在独立断网容器中判分。项目规则、制造档位、原理图和参考清单均取自题库。未执行附件脚本或重跑模型。
- [KiCad 基镜像](../openpcb/versions.py)为 `kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729`。本次判分镜像内容 ID 为 `sha256:3be2a557dc5ed150ef40935ba3a145610a2e10fca131dfa8faef413a92fcc8a6`。

### 原件直判的共同差异

所有原件的板文件版本均为 `20260206`，生成器版本为 10.0。18 次[官方 worker](../openpcb/sandbox_judge.py#L31-L36) 均因缺少 DRC 版本证据退出，报 `unexpected DRC engine version: None`。在同一镜像内直接调用[判定器](../openpcb/judge.py#L2391-L2435)，18 次均为 `BLOCKED / INTEGRITY_PARSE_FAILED`，另用 `kicad-cli pcb drc` 逐板核实，全部返回 3 和 `Failed to load board`。因此原件的过检、DRC、未连、线长、过孔、Craft 和 S2 判分值均记为 **—**。载入失败不能计入布线失败数，也不能当作零报错。

## 兼容复验逐题对照

表内每格是附件报告与两次兼容复验相同的值。过检取 S1 的 L1/L2 联合结果，DRC 只数错误，未连接另列。线长按[判定器](../openpcb/judge.py#L2282-L2327)以毫米计，Craft 满分 100。S2 按通过、失败、阻断的顺序列规则数，所有行的评估器错误数均为 0。

### Gemini-4-Neon

| 题目 | 过检 | DRC | 未连 | 线长 mm | 过孔 | Craft | S2 过/失/阻 | 逐项差异 |
|---|:---:|---:|---:|---:|---:|---:|:---:|:---:|
| temperature-display | PASS | 0 | 0 | 223.128 | 0 | 100 | 3/0/1 | 一致 |
| solar-sensor | PASS | 0 | 0 | 243.492 | 5 | 100 | 3/1/1 | 一致 |
| vpp-maker | PASS | 0 | 0 | 361.998 | 9 | 100 | 3/0/1 | 一致 |
| sop-flash | PASS | 0 | 0 | 605.878 | 9 | 100 | 2/1/1 | 一致 |
| pico-rgb | PASS | 0 | 0 | 790.837 | 20 | 100 | 1/1/2 | 一致 |
| uni-s3 | PASS | 0 | 0 | 1801.147 | 38 | 100 | 2/3/1 | 一致 |
| power-mon | PASS | 0 | 0 | 2200.466 | 26 | 100 | 2/1/1 | 一致 |
| drum-io | PASS | 0 | 0 | 1781.224 | 15 | 100 | 2/2/1 | 一致 |
| pressure-control | PASS | 0 | 0 | 2616.892 | 45 | 90 | 1/1/3 | 一致 |

合计 9/9 过检，0 条 DRC 错误，0 处未连接，10,625.062 mm，167 个过孔，Craft 均值 98.9。

### MiniMax-M4

| 题目 | 过检 | DRC | 未连 | 线长 mm | 过孔 | Craft | S2 过/失/阻 | 逐项差异 |
|---|:---:|---:|---:|---:|---:|---:|:---:|:---:|
| temperature-display | PASS | 0 | 0 | 205.690 | 1 | 100 | 3/0/1 | 一致 |
| solar-sensor | PASS | 0 | 0 | 208.998 | 8 | 100 | 3/1/1 | 一致 |
| vpp-maker | PASS | 0 | 0 | 333.421 | 17 | 100 | 3/0/1 | 一致 |
| sop-flash | PASS | 0 | 0 | 584.186 | 8 | 100 | 2/1/1 | 一致 |
| pico-rgb | PASS | 0 | 0 | 779.005 | 32 | 96 | 1/1/2 | 一致 |
| uni-s3 | PASS | 0 | 0 | 1646.077 | 60 | 94 | 2/3/1 | 一致 |
| power-mon | PASS | 0 | 0 | 2160.827 | 63 | 100 | 2/1/1 | 一致 |
| drum-io | PASS | 0 | 0 | 1325.285 | 26 | 100 | 2/2/1 | 一致 |
| pressure-control | FAIL | 4 | 6 | 2522.668 | 76 | 88 | 1/1/3 | 一致 |

合计 8/9 过检，4 条 DRC 错误，6 处未连接，9,766.157 mm，291 个过孔，Craft 均值 97.6。总量包含未完成的 pressure-control，不宜用总线长推断布线效率。

### 两块层次原理图板

| 题目 | 当前原理图构成 | 两组完整子图的原理图错误 / 警告 | 仅根图对照的错误 / 警告 |
|---|---|---:|---:|
| power-mon | PowerMon、three_outputs、untitled | 0 / 0 | 0 / 57 |
| pressure-control | ESP12E、Automatic Load Switchover、Battery Charger、MOSFETs | 0 / 0 | 0 / 87 |

附件说明本机裁判额外复制了子图。旧 worker 只带同名根图，[172137c](https://github.com/NutPCB/nutpcb-bench/commit/172137c) 已改为[按清单校验并复制全部子图](../openpcb/task_files.py#L19-L41)。在兼容副本上单独省略子图运行 KiCad 9 严格 DRC，两组都产生上述 `extra_footprint` 警告，DRC 错误与未连接数不变。该对照只隔离子图影响，未放宽正式 worker 的输入要求。

- **power-mon** 两组均过检，DRC 和未连接均为 0。
- **pressure-control** Neon 过检。M4 的 4 条错误包括两条悬空线端（`Net-(D17-K)`、`Net-(U16-EOC)`），以及两条 `U13-VM` 与 `U13-PFI` 之间的间距错误（实测均为 0.1979 mm，要求 0.2000 mm）。另有 6 处未连接。L1、L2 均失败，和附件一致。

### 兼容转换与交叉检查

所有转换均在单独副本进行。两条路径均沿用原走线顺序、坐标、线宽、层、过孔尺寸、钻孔和已有填铜多边形，没有重新布线。逐份核对去除网络编码后的线段与过孔记录，以及所有已填铜多边形的文本。转换件有独立摘要，不能替代原件的提交身份。

1. **保留候选板主体。** 使用冻结题面的 KiCad 9 文件版本、生成器版本、setup 和网络编号表。按名称恢复焊盘和走线网络编码，补回禁布区的空网络和铜区的网络名，移除 KiCad 10 新增的 `duplicate_pad_numbers_are_jumpers no`。保留候选板封装、焊盘和板框，交由当前 Integrity 对照冻结参考清单。
2. **冻结题面回放。** 只把原始线段、过孔和新增的 GND 铜区按同样的网络编码写回 KiCad 9 剥线题面。固定设计取自题库。这条路径单独不能证明候选板保留了固定设计。两路共 36 次兼容判分均通过 Integrity，逐题表内结果相同。
3. **原文几何核验。** 原件没有布线圆弧。独立读取 18 份原件的线段端点与过孔，按 [KiCad 读取器](../openpcb/kicad_runner.py#L454-L455) 将端点毫米值舍入到四位，再求欧氏长度之和并保留三位。线长、线段数和过孔数均吻合。Neon 的 pressure-control 若直接使用文本全精度端点会得到 2,616.891 mm，按判分口径为 2,616.892 mm。

有两处转换细节会影响解释。

- **M4 vpp-maker** 的 105 条线段和 17 个过孔已使用数字网络编号。副本保留数字，按冻结题面的 KiCad 9 网络表解释。该映射下 Integrity 通过、无未连接、无 DRC 错误，且逐条 S2 吻合。未在原生 KiCad 10 中独立验证编号解释。
- **M4 drum-io** 的 B.Cu GND 铜区保存了填铜多边形。KiCad 9 写出的现代填铜使用 `(filled_areas_thickness no)`，原件省略此项。保留原多边形并补回该标记后，DRC 为 0。只省略标记会触发旧版填铜解释，产生 205 条间距报错，例如要求 0.3000 mm、实测 0.1505 mm。此时 R1 最大空洞从 1.2034 mm 变成 1.000485 mm，最差网络从 SDA 变成 SCL，总未覆盖长度从 6.562398 mm 变成 5.232295 mm，状态仍为 FAIL。独立用 KiCad 9 重新填铜的对照也得到 0 条 DRC 错误，但该对照改变多边形，未用于表内判分。

### S2 试运行

在相同 KiCad 9.0.9 环境中提取几何，按[脚本 14 的规则流程](../scripts/14_v04_s2_shadow_leaderboard.py#L149-L175)复算。附件所列基线采用 [S2 v0.4.2](https://github.com/NutPCB/nutpcb-bench/blob/276d501/openpcb/s2_verifier.py)，本次复验采用 [S2 v0.4.3](https://github.com/NutPCB/nutpcb-bench/blob/2b2f4fe/openpcb/s2_verifier.py)，这批板的结果一致。按模型、题号、规则 ID 对照附件，82/82 条的状态、原因和指标对象一致。两组各有 19 PASS、10 FAIL、12 BLOCKED、0 EVALUATOR_ERROR。相同汇总不代表逐条状态相同，例如 drum-io 的 R1 / C1 在 M4 为 FAIL / BLOCKED，在 Neon 为 BLOCKED / FAIL。S2 不参与过检或排名，18 份兼容副本的 L3 均未判定，L4 均未执行。

## 正式榜单资格

**两组均为 NO-GO。** 附件披露两组使用本机 KiCad 10.0.8、MCode、自写布线脚本，未使用外部自动布线器。方法标签取自附件，未独立审计机器上所有工具调用。兼容复验只核成板，无法追溯证明原运行符合统一的容器隔离、时间预算与退出规则。

[单题时间上限](../schemas/benchmark-run.schema.json#L226-L233)为 3,600 秒。[运行协议](../runtime/README.md)按每题独立计时。附件 `summary.json` 记录 Neon 九题合计 3,871.3 秒，最长单题 795.2 秒，合计超过 3,600 秒不构成单题超时。M4 合计 28,887.0 秒，其中 pressure-control 为 22,954.0 秒，附件披露人工中止后采用最后保存的板。不能据此确认到时刻 3,600 秒的提交状态。

包内 `session_metrics_18.json` 另记 Neon 合计 3,739.8 秒、M4 合计 28,802.4 秒，M4 的 pressure-control 为 22,953.4 秒。两套计时字段不同，均不足以替代官方计时证据，也不改变上面的资格判断。

按 `session_metrics_18.json` 汇总，两组 token 均以缓存读取为主，且每个模型每题只运行一次，因此不据此推断成本或比较模型优劣。

## 核验索引

`meta/summary.json` SHA-256 为 `46eed30bcc1b49efbb15eae29d267475d98774f331df3a25f78647f21bce735d`。以下索引可供持有原包者核对。原板、日志、转换板和判分文件均未随报告分发。

<details>
<summary>18 份原件及保留候选板主体的兼容副本 SHA-256</summary>

| 模型 | 题目 | 原件 | 兼容副本 |
|---|---|---|---|
| m4 | temperature-display | `bd110c15ed9aef3e4d96672423ba813b1a1a50ac6ad9a97031e0039eaad86ee1` | `1320db42cf640f7ed69b996d364133d8b213adc9051fbe7c486aa741edc7c555` |
| m4 | solar-sensor | `a66be820b64c0c943222e201d82dd91f69e82f403e1277ce5d1826ad3b93adf3` | `b2b97c08334ad48a8fa359f8371a0433d8e575367df46eb689e549cebee787bc` |
| m4 | vpp-maker | `bf91bf14e0748a34640bef2517421498f744a9240f32194b1fe309e02fc52020` | `f80b45b9921a602b23dc8a79d7c76e5c0989c90496bd47942b62704523d8ca75` |
| m4 | sop-flash | `7fcd707f52133876b184f41fe4e3ace82ef6ff0d85d38d3b2290abf4ace8126a` | `d6eeebd996dff56f2b366bf667ef8e969f4e393272f4d0673e83c2bad2771d84` |
| m4 | pico-rgb | `4aa6ad16e66263d59adf70be96bc341b7b7a6871b44f5c401d92e538ebc9a00b` | `46d8cc6140f9e753002c6ba75b7e49c27cedac8927df0fed58d8bb2b8b9047d4` |
| m4 | uni-s3 | `5560eb62e54779d2f8fc652040c931a2e96af8c9b97441761eef2c28b6e7064f` | `b6d7696110b8ff10402701fff52a7cd57bd2f317a896b4c9376469c87eca49a7` |
| m4 | power-mon | `0a7f8f5d5de0695b39ac01253346137c0d7c51db8a33d94fec3a006922e78cc0` | `364b0bd24f2b8add9f9e38069024a278e2c81a5f4467f03d833c2604f3c4f10d` |
| m4 | drum-io | `dee6f1eb3ee396616e565f0f72b12f8cad1967ad9e0668d6d275cd6cd71aae8d` | `5b9d87816f517807edf76b09b4c967a9bd74c10adb5db1831a8a12ce7116eef6` |
| m4 | pressure-control | `4f2df65a67476fdeb1f6137c60af0e85983d93c53c59eaa7cd99478fc4a50ab5` | `d5f63bff5902dcfe83481bd2167c88d38957be842ab6bad7ad01ed929d4a0973` |
| neon | temperature-display | `21798709dd4f33b4c2811c756b25951892de3a22325682a038fd81169804c885` | `a5106c1cca29b056516c2a036fc75461658ed77cd23d21a88db13623458b7411` |
| neon | solar-sensor | `ba4db085649fb8fb3e423f0215aa70712923a5e1f0150df6bf3f70b5e6cccc87` | `90f0b4538127b706acdcf665dfb7063c42918f1c6fec61449cd31d93488b0775` |
| neon | vpp-maker | `f65ad00b62bed55695c76e771e9c9ecbf4c4a9545f4fc650264aa8ecdfc9965e` | `6dd6e3e78542f307e383373738df76bc3b00f6629b9b87d2e1b77bb1ff05e0f3` |
| neon | sop-flash | `4dc81122ed84f7db623cf20b10aac7a4338b1263989424596905c9c687f80614` | `536e39e40868d3bff754c85f7245ae4ca97940f0131b9bc5dec375844a290730` |
| neon | pico-rgb | `34286f4bf28bbd80dcdb06776c6bfb7e3bc2b53cdb8d53c0a5ae9c22d35b44d4` | `9c33be4fa9f348b4c72c6048e3b60b598413a030c26d8a2bc1bf403ade80a975` |
| neon | uni-s3 | `9c9c459f44875937b2cc821036b4396319fee0b70a2a9177aa853424b519576b` | `88f28150ea21058c1252ad10510e93e1ac70a211cb60f18b6b022e70ad564c1a` |
| neon | power-mon | `ebd4d598fe424c3f61797344cde23dbdb01811aef72a25177995f4c77cbbb2eb` | `8a022c8af2a18a06e169744d2a009b496b446fd09fc1fc92611b07932f44aa12` |
| neon | drum-io | `9c8f1a82a0b90703e984427730b4f87b914a256918cadfc1ada8fb57d62d0d57` | `8df51ed091364bf503d2adb143eb4149874c508acbad9057fee2226dd683a2d4` |
| neon | pressure-control | `b03d6227a24d6496c0a579fdf9dd03652c99a06736daacbdcc3483429d6ce0ed` | `6d8e22aed3baecbbee1ee550201622fcf99619f46ae0d96fb6032d5cfccd29cc` |

</details>
