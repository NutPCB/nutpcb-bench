# Freerouting · S1 项目下限对照

**九题 DRC 报错总计从 302 条降至 3 条。硬门槛仍为 6/9，逐题通过状态没有翻转。**
差异全部来自 pressure-control。旧、新两次都没有未连接，原始 DRC 均为 7/9 通过。

[历史行](../results/v0.4/freerouting_rerun.json) 使用 electrical-judge-v0.4.0。
[新基线](../docs/data/freerouting-project-minima.json) 使用 electrical-judge-v0.4.1
和 `project-default-floors-v1`。两行使用同一组九题、同一个 Freerouting 2.6.0
二进制和 KiCad 9.0.9。路由限时 45 秒，最多 15 轮，单线程。
报错数按 KiCad 报告中的错误条目求和，未连接另计。[同版本对照与计数限制](../research/drv/README.md)
记录了旧导出在 v0.4.1 复跑仍为 302。条目数可能被截断，也可能在同一过孔上触发多条规则。

| 题目 | 旧 DRC | 新 DRC | 新未连 | 新 L1/L2 | 新线长 mm | 新过孔 | 新路由秒 |
|---|---:|---:|---:|---|---:|---:|---:|
| temperature-display | 0 | 0 | 0 | 通过 | 222.059 | 0 | 4.020 |
| solar-sensor | 0 | 0 | 0 | 通过 | 239.832 | 2 | 3.519 |
| vpp-maker | 0 | 0 | 0 | 通过 | 413.302 | 4 | 5.601 |
| sop-flash | 0 | 0 | 0 | 通过 | 590.590 | 4 | 3.376 |
| pico-rgb | 0 | 0 | 0 | 失败 | 759.906 | 12 | 3.793 |
| uni-s3 | 0 | 0 | 0 | 通过 | 1700.762 | 30 | 4.486 |
| power-mon | 1 | 1 | 0 | 失败 | 2267.806 | 17 | 4.073 |
| drum-io | 0 | 0 | 0 | 通过 | 1863.609 | 8 | 6.856 |
| pressure-control | 301 | 2 | 0 | 失败 | 2709.892 | 50 | 22.206 |

- pressure-control 的默认线宽、过孔外径、钻孔从 0.20 / 0.60 / 0.30 mm
  提至 0.40 / 1.40 / 0.50 mm。成板 B.Cu 的 PWR_{out} 仍有两段 0.30 mm 走线，
  长度分别为 0.6695 和 0.4463 mm。默认值约束导出输入，成板要独立检查。
- power-mon 的一处间距为 0.1975 mm，项目要求 0.20 mm。
- pico-rgb 使用 0.254 mm 钻孔，符合原项目下限，低于经济档 0.30 mm。原始 DRC
  通过，制造门槛失败。此次只对齐项目设置，保留原判分规则。

新旧总线长分别为 10,767.758 和 10,669.602 mm，总过孔分别为 127 和 128。
新一轮路由进程累计 57.930 秒，旧记录为 48.822 秒。计时不含导出、导入和判分。
表格采用首次完整重跑，另一次独立重跑累计 55.137 秒。两轮九题的 DSN 摘要、
DRC、未连、过检、线长、过孔和 Craft 均逐项一致。成板原始摘要不同。
仅在本地对照时移除顶层 segment、arc 和 via 的 UUID，并按对象内容排序，
九块板的这些对象及其余文件内容均一致。未改写判分文件。两次运行不足以估计
耗时分布，也无法推断其他板型的提升。

## 实现与复核

[导出器](../openpcb/dsn_export.py) 在隔离副本中读取原项目全局最小值及 KiCad 实际设置，
仅在内存中提高默认网络类。非默认类的显式参数、判分项目和布线文件不被改写。
孔径提升后，过孔外径同时满足原外径、项目外径和钻孔加两倍最小环宽。
导出前按 KiCad 的输出精度向上取整。回读时核对结构和默认类两处线宽、过孔绑定、
孔径及各铜层焊盘外径。缺失或不一致时中止，不向路由器交付该文件。
自定义规则、非默认类、工艺档位和最终走线仍由成板检查处理。

在本轮本地复核中，八个 DSN 与先前原始默认值复跑的导出逐字节一致，
pressure-control 与 [#23 的受控对照](../research/drv/route.py) 处理后的 DSN
逐字节一致。下列命令从仓库根目录执行，需要 Docker 和仓库 Python 环境。

```sh
python -m openpcb.routers --fetch-freerouting
python scripts/12_v04_freerouting_rerun.py --run-dir data/samples/project-minima --jobs 1
NUTPCB_DSN_LIVE=1 python -m unittest discover -s tests -p test_dsn_export.py
```

每次使用新的运行目录。`freerouting_rerun.json` 保留本机产物路径供复算，
`freerouting-project-minima.json` 为公开摘要，包含输入板、DSN、成板和二进制摘要，
以及纳米单位的项目下限、原始默认值和导出值。独立复跑的时间、UUID 和成板摘要可能不同。
