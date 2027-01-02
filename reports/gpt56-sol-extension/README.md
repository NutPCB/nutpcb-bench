# GPT-5.6 Sol · 扩展题单独评测

**扩展集 L1/L2 通过 11/12。** 12 块板的 KiCad DRC 错误和未连接均为零。仅 motor-bridge 未达到线宽下限。扩展集不计入 S1 主榜分母。求解累计 2,180.45 秒，已知 3,319,791 tokens，估算 5.53899375 美元。

| 题目 | 过检 | DRC 错误 | 未连接 | 线长 mm | 过孔 | Craft | 求解秒数 | 输入 | 其中缓存读取 | 输出 | 总 token | 估算美元 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| motor-bridge | FAIL | 0 | 0 | 130.783 | 5 | 100 | 41.85 | 65,024 | 53,327 | 2,060 | 67,084 | 0.16153600 |
| mouse-tracker | PASS | 0 | 0 | 315.884 | 7 | 82 | 404.38 | 551,943 | 517,811 | 11,660 | 563,603 | 0.82194050 |
| can-distributor | PASS | 0 | 0 | 504.308 | 0 | 44 | 82.20 | 203,656 | 153,223 | 3,876 | 207,532 | 0.50804150 |
| camera-imu | PASS | 0 | 0 | 221.686 | 16 | 92 | 119.31 | 381,504 | 346,326 | 6,501 | 388,005 | 0.58798050 |
| loop-preamp | PASS | 0 | 0 | 297.179 | 3 | 100 | 142.83 | 74,991 | 63,069 | 2,500 | 77,491 | 0.18101325 |
| usb-uart | PASS | 0 | 0 | 323.414 | 15 | 84 | 164.93 | 413,896 | 365,892 | 3,208 | 417,104 | 0.57916225 |
| lora-hat | PASS | 0 | 0 | 440.944 | 18 | 86 | 186.09 | 158,101 | 144,478 | 4,091 | 162,192 | 0.28004900 |
| body-controller | PASS | 0 | 0 | 1,189.940 | 37 | 90 | 94.00 | 121,467 | 105,570 | 2,876 | 124,343 | 0.23837250 |
| servo-robot | PASS | 0 | 0 | 1,069.229 | 32 | 88 | 98.63 | 306,344 | 258,174 | 4,013 | 310,357 | 0.55046450 |
| fan-controller | PASS | 0 | 0 | 606.890 | 19 | 100 | 189.84 | 324,344 | 302,069 | 9,073 | 333,417 | 0.56234950 |
| isolated-ldo | PASS | 0 | 0 | 876.639 | 11 | 96 | 217.80 | 328,217 | 303,254 | 7,260 | 335,477 | 0.52535200 |
| macro-pad | PASS | 0 | 0 | 4,918.793 | 216 | 6 | 438.58 | 326,619 | 294,882 | 6,567 | 333,186 | 0.54273225 |

按 L1 与 L2 硬门槛统计。KiCad 错误与未连接分列，Craft 仅供观察。12 份完成判分的候选板各经两个隔离容器复算，除 DRC 运行耗时外结果一致。L3 未判定，L4 未执行。

## Craft 扣分

12 题有 Craft 记录，等权平均 80.67/100，中位数 89/100，9 题有角度扣分。Craft 不参与 L1/L2 过检。

- mouse-tracker 的走线角度低于 135°（GND 1 处、MISO 1 处、MOSI 1 处、MOTION 1 处、SCLK 3 处、VIN 1 处、nCS 1 处），共扣 18 分，Craft 为 82/100。
- can-distributor 的走线角度低于 135°（Net-(J1-RX) 2 处、Net-(J1-TX) 1 处、Net-(J2-RX) 1 处、Net-(J2-TX) 1 处、Net-(J3-RX) 1 处、Net-(J3-TX) 1 处、Net-(J4-RX) 1 处、Net-(J4-TX) 1 处、Net-(J5-RX) 1 处、Net-(J6-RX) 1 处、Net-(J6-TX) 1 处、Net-(J7-RX) 5 处、Net-(J7-TX) 3 处、Net-(J8-RX) 5 处、Net-(J8-TX) 3 处），共扣 56 分，Craft 为 44/100。
- camera-imu 的走线角度低于 135°（/IMU_INT 1 处、/IMU_nRST 1 处、GND 2 处），共扣 8 分，Craft 为 92/100。
- usb-uart 的走线角度低于 135°（/D+ 2 处、/RX 2 处、GND 4 处），共扣 16 分，Craft 为 84/100。
- lora-hat 的走线角度低于 135°（+5V 2 处、/SCLK 1 处、GND 4 处），共扣 14 分，Craft 为 86/100。
- body-controller 的走线角度低于 135°（+3.3V 2 处、/EXT_IN1 1 处、/LOAD_PWM 2 处），共扣 10 分，Craft 为 90/100。
- servo-robot 的走线角度低于 135°（GND 3 处、NRST 1 处、PC6 1 处、TIM3_CH2 1 处），共扣 12 分，Craft 为 88/100。
- isolated-ldo 的走线角度低于 135°（GND 1 处、Net-(J103-Pin_1) 1 处），共扣 4 分，Craft 为 96/100。
- macro-pad 的走线角度低于 135°（/02_MCU_ESP32S3/BOOT0 1 处、/02_MCU_ESP32S3/COL3 1 处、/02_MCU_ESP32S3/ENC_A 1 处、/02_MCU_ESP32S3/ENC_B 1 处、/02_MCU_ESP32S3/JOY_SW 1 处、/02_MCU_ESP32S3/ROW3 1 处、/02_MCU_ESP32S3/TOUCH_1 1 处、/04_RGB_LEDs/LED_D7 1 处、/04_RGB_LEDs/LED_DIN_1 1 处、/V_LED 13 处、GND 9 处、Net-(J1-D+-PadA6) 1 处、Net-(J1-D--PadA7) 2 处、Net-(LED1-DOUT) 1 处、Net-(LED10-DOUT) 1 处、Net-(LED11-DOUT) 1 处、Net-(LED12-DOUT) 1 处、Net-(LED16-DOUT) 1 处、Net-(LED17-DOUT) 1 处、Net-(LED19-DOUT) 1 处、Net-(LED20-DOUT) 1 处、Net-(LED3-DOUT) 1 处、Net-(LED5-DOUT) 1 处、Net-(LED6-DOUT) 2 处、Net-(LED8-DOUT) 1 处），共扣 94 分，Craft 为 6/100。

### macro-pad 的低分复核

该板通过 L1/L2。Craft 记录 47 处普通直角，每处扣 2 分，得分 6/100。在两个临时副本上分别执行 [走线重排并替换 UUID、直线共线拆段](../../scripts/ble_rejudge.py)，同一判分镜像得到相同的完整 Craft 明细和硬门槛结论。两个副本均不计入成绩或模型用量。

## 未通过的题目

- motor-bridge 判定为 FAIL。`L2_FAB_MIN_TRACK` × 1。
  - KiCad 原始 DRC 为 0，未连接为 0。项目最小线宽设为 0，题面明确要求遵守经济档的 0.127 mm 下限。复查留存板，76 段走线中有两段 F.Cu 上的 GND 线宽为 0.100 mm，低于下限 0.027 mm。两段相接于 (165.4449, 87.2290) mm，长度分别约 0.1490 和 0.1857 mm。剥线输入中无走线。

## 运行条件

- 与 [GPT-5.6 Sol 主榜](../gpt56-sol-s1/benchmark-run.json) 使用相同的求解和判分镜像摘要。12 题参考清单与 [GPT-6.2 Sol 扩展题记录](../gpt62-sol-extension/usage.json) 一致。新旧题包使用的求解镜像摘要和重试字段不同。仅在比对时还原这两项，12 份题包和提示词的 SHA-256 均与旧记录匹配。实际运行使用新题包。
- [题目来源](https://github.com/NutPCB/nutpcb-bench/blob/760c93ce53a7b00a16f8064f4322388fac17de27/docs/data/routing-extension.json)与[运行脚本](https://github.com/NutPCB/nutpcb-bench/blob/a3d78913c48dc9c10b9044c17ffe7754acf01b0a/scripts/18_hosted_solver.py)。每题从锁定的源文件重新制题，计时前生成的题包与提示词摘要逐项匹配。
- 内部运行 `gpt-5.6-sol`，API 回传同名模型，无更细构建号。medium 推理，Standard 服务，prompt v2。每题独立上下文和断网求解容器，官方 Linux amd64 镜像含 KiCad 9.0.9、Freerouting 2.6.0，另用 electrical-judge-v0.4.3 判分。运行记录可确认 Python 中继，无法据此确认具体布线方法。
- 最多四题并发。单题 3,600 秒，包括容器启动、请求等待、重连和命令执行，不含制题和判分。未设额外 token 上限，无在线裁判反馈、人工接管或任务重启。累计耗时为逐题求解时间之和。

## 用量与费用

共 215 次请求尝试，含 5 次重试，收到 210 份完整用量回执。传输重试计入原任务耗时，整题重启为零。输入 3,256,106 tokens，其中缓存读取 2,908,075，30 分钟与 12 小时写入分别为 347,401 和 0。输出 63,685，已含推理 token。

按 [OpenAI 模型标准价](https://developers.openai.com/api/docs/models/gpt-5.6-sol)逐请求估算。每百万 token 的普通输入、缓存读取、30 分钟写入、12 小时写入和输出依次为 5、0.50、6.25、12.50、30 美元。单次输入超过 272,000 时，整次请求输入及缓存按两倍、输出按 1.5 倍计，共 0 次。无用量回执的中断可能产生额外费用，实际账单以平台为准。

- mouse-tracker 请求中断记录为 stream (TimeoutError)。
- loop-preamp 请求中断记录为 stream (TimeoutError)。
- usb-uart 请求中断记录为 stream (TimeoutError)。
- lora-hat 请求中断记录为 stream (TimeoutError)。
- fan-controller 请求中断记录为 headers (RemoteDisconnected)。

[判分与运行环境](benchmark-run.json) · [题包摘要、逐请求用量与重试](usage.json)。候选板留在本地，不分发原板、模型内容、原始会话或 API 凭据。
