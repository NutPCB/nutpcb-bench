# Routing extension · 12 道独立练习

The original S1 leaderboard stays at nine tasks. These twelve public practice tasks
have no contestant scores. Original-board checks and router calibration are separate.
All task titles and instructions are also available in the [catalog](../docs/data/routing-extension.json).

沿用仓库的 Python 环境与 Docker，使用 KiCad 9.0.9 固定摘要镜像及 electrical-judge-v0.4.1。
取题只需第一条命令。第二条另需按仓库说明安装 Freerouting 2.6.0。

```sh
python scripts/16_extension.py --repeat motor-bridge fan-controller
python scripts/16_extension.py --repeat --calibrate lora-hat
NUTPCB_EXTENSION_WORK="$PWD/data/samples/extension" python -m unittest discover -s tests -p test_routing_extension.py
```

脚本按 [逐项署名和许可证](../THIRD_PARTY_NOTICES.md#unranked-routing-extension)
从固定 Git 提交校验项目文件与许可证摘要，在本地生成剥线板和 task.json。
命令最后一行 JSON 的 directory 指向题面目录。只将题面目录复制到独立工作区，
保留原目录供重验。自动运行沿用 scripts/15_run_benchmark.py 的参数，另加
`--cohort extension` 并单独指定输出目录。默认仍走 S1，不能混跑两组。
扩展题源公开，取题缓存、原板和历史结果不能挂进解题容器。

## 筛选边界

[筛选记录](routing-extension-screen.json)按 PCB 文件 SHA-256 去重，共 187 个文件。
105 个剥线后 DRC 有错误，30 个原理图一致性有错误，2 个未取得有效检查，
10 个未继续验证。进一步检查中，14 个原板 DRC 报错或存在未连接，
3 个固定几何检查未过，2 个剥线前后清单不符，8 个缺少 L1/L2 通过证据，
1 个合格备选，12 个纳入。未继续的项目不计作失败。此样本经过选择，不能估计任意板的成功率。
7 个六层样本中，6 个在剥线 DRC 阶段停下，1 个在原板 DRC 阶段停下。

入门 ≤80、中档 81–200、挑战 >200 焊盘，分别 3、6、3 题。7 块双层、5 块四层。
焊盘档只反映规模。另列可布网络数、器件数、板面积（cm²）、焊盘密度和 U/IC 参考标号数，
可区分重复按键、控制器、射频与电源等负载。没有按成绩调整难度。
全组原板 KiCad 错误、未连接和原理图差异错误均为零，警告另见清单。
剥线保留固定几何、覆铜区与项目规则，重复生成必须字节一致，并检查无残留走线、弧线或过孔。
原板与重布线至少有一种通过 L1/L2。所有原板 L3 未判定，L4 未执行。

## 校准记录

Freerouting 2.6.0 单线程、最多 15 轮、布线限时 45 秒。校准中 7 题通过 L1/L2，
3 题有产物但未通过，2 题无可评分产物。原板有 11 块通过 L1/L2。
lora-hat 原板的钻孔与环宽低于经济档要求，独立重布线后通过。
isolated-ldo 在 DSN 导出阶段失败，macro-pad 超时。两者只确认原板通过，未确认自动重布线能过。
校准的输出摘要标记单次产物。重跑的耗时、走线和文件摘要可能变化。

| ID | 焊盘 | 网络 | 层 | 原板 L1/L2 | 重布线状态 | DRC 错误 | 未连 | 重布 L1/L2 | 线长 mm | 过孔 | 路由秒 |
|---|---:|---:|---:|---|---|---:|---:|---|---:|---:|---:|
| motor-bridge | 55 | 14 | 2 | PASS | OK | 0 | 0 | FAIL | 130.783 | 5 | 3.415 |
| mouse-tracker | 56 | 12 | 2 | PASS | OK | 0 | 3 | FAIL | 217.557 | 4 | 4.762 |
| can-distributor | 60 | 16 | 2 | PASS | OK | 0 | 0 | PASS | 504.308 | 0 | 4.348 |
| camera-imu | 89 | 16 | 2 | PASS | OK | 49 | 0 | FAIL | 222.48 | 11 | 4.347 |
| loop-preamp | 92 | 16 | 2 | PASS | OK | 0 | 0 | PASS | 297.179 | 3 | 3.989 |
| usb-uart | 97 | 16 | 2 | PASS | OK | 0 | 0 | PASS | 323.414 | 15 | 4.903 |
| lora-hat | 129 | 14 | 4 | FAIL | OK | 0 | 0 | PASS | 440.944 | 18 | 8.441 |
| body-controller | 175 | 32 | 2 | PASS | OK | 0 | 0 | PASS | 1189.94 | 37 | 14.285 |
| servo-robot | 194 | 36 | 4 | PASS | OK | 0 | 0 | PASS | 1069.229 | 32 | 10.71 |
| fan-controller | 204 | 25 | 4 | PASS | OK | 0 | 0 | PASS | 608.241 | 19 | 3.861 |
| isolated-ldo | 220 | 28 | 4 | PASS | DSN_EXPORT_FAIL | — | — | — | — | — | — |
| macro-pad | 607 | 100 | 4 | PASS | TIMEOUT | — | — | — | — | — | 45.0 |
