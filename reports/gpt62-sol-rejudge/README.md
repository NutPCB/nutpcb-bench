# GPT-6.2 Sol 原板重判与 21 题 BLE 自检

**同一批 Sol 主榜原板，v0.4.2 冻结结果为 8/9，v0.4.3 重判为 9/9。** 变化只在 `power-mon` 的 L1 连通性。保留 [#41 原始报告](../gpt62-sol-s1/README.md) 和[原始用量](../gpt62-sol-s1/usage.json)。没有再次求解、消耗模型 token 或更新网站排名。两个结果来自同一次求解，不能合并统计。

## 主榜重判

| 题目 | v0.4.2 | v0.4.3 | DRC 错误 | 未连接 | 线长 mm | 过孔 | Craft |
|---|---|---|---:|---:|---:|---:|---:|
| temperature-display | PASS | PASS | 0 | 0 | 207.770 | 0 | 100 |
| solar-sensor | PASS | PASS | 0 | 0 | 215.162 | 3 | 100 |
| vpp-maker | PASS | PASS | 0 | 0 | 359.145 | 4 | 100 |
| sop-flash | PASS | PASS | 0 | 0 | 578.617 | 1 | 100 |
| pico-rgb | PASS | PASS | 0 | 0 | 800.221 | 1 | 100 |
| uni-s3 | PASS | PASS | 0 | 0 | 1675.725 | 14 | 100 |
| power-mon | FAIL | PASS | 0 | 0 | 2205.146 | 0 | 100 |
| drum-io | PASS | PASS | 0 | 0 | 1864.498 | 10 | 100 |
| pressure-control | PASS | PASS | 0 | 0 | 2662.453 | 11 | 100 |

[逐题重判 JSON](benchmark-run.json) 记录新判分镜像及独立运行 ID。候选板 SHA-256、求解环境、求解耗时和用量沿用原记录。9 题的原始 DRC 摘要（不含计时）、布线指标及 Craft 逐项未变。通过指 S1 的 L1/L2，L3 未判定，L4 未执行。S2 仅共享焊盘提取逻辑，不参与本次门禁。

### 为什么只有 power-mon 改判

`P21` 上的背面自定义焊盘 `JP12.2` 有伸出矩形锚点的铜面。将该焊盘单独恢复为旧矩形近似，Python 图重现断网。读取 KiCad 有效铜形，Python 图和 KiCad 原生检查均无断网。[原始证据](../gpt62-sol-s1/README.md#power-mon-的-p21-复核)列出了坐标和 UUID。

- 提取器用 KiCad 9.0.9 的 `GetEffectivePolygon` 读取自定义焊盘各层外环和孔洞。曲线使用 KiCad 的内侧多边形逼近。铜形使用板上坐标，偏移铜心取 `ShapePos(layer)`，钻孔继续用锚点。新版参考清单绑定各层有效轮廓摘要。旧格式投影只用于校验原任务来源。
- L1 断网以 `BuildConnectivity()` 后的原生未连接数为准。缺失或非法计数阻断判分。严格 DRC 独立检查未连接和跨网短路。Python 近似连通图只用于诊断。
- [定点回归](../../tests/test_ble_rejudge.py)仅在副本移除接触该焊盘的线段 `3511b40c-d3bf-404b-ad42-c76363b49edb`，原生图和 DRC 均从 0 变为 2 处未连接，L1 指向 P21，硬门槛转为 FAIL。

## BLE 自检

取上述 9 份 Sol 主榜板和 [GPT-6.2 Astra 的 12 份扩展板](../gpt62-astra-extension/README.md)，每题一份已布线候选。每份原板均在两个隔离判分容器复算，除 DRC 计时外 21/21 一致。每次编辑都从原件另取副本。扩展题不进入 Sol 分母。

| 单独施加的编辑 | 验证条件 | 命中 |
|---|---|---:|
| 逆序排列直线记录并重建 UUID | 硬门槛、各层状态、原生未连接、DRC 错误与未连接、线长、过孔、完整 Craft 不变 | 21/21 |
| 一根水平或竖直线段精确等分 | 同上，允许线段条数增加 | 21/21 |
| 同层跨网桥接 | 硬门槛 FAIL，原始 DRC 报错，命中 L1_GEOM_CROSS_NET_SHORT | 21/21 |
| 删除一根直线段 | 硬门槛 FAIL，原生图和 DRC 均有未连接，命中 L1_NET_DISCONNECTED | 21/21 |
| 一段线缩至 0.01 mm | 硬门槛 FAIL，命中 L2_FAB_MIN_TRACK | 21/21 |

故障必须命中指定规则，可能同时触发其他规则。BLOCKED、判分异常、仅其他规则报错均不算检出。线宽违规中有 11 例仍通过原始 DRC，均由独立工艺下限拦截。扣分体现在 S1 单题通过变为失败，Craft 单独计角度。

首轮自检还发现扩展题 `servo-robot` 调换记录顺序后 Craft 从 94 变为 98。局部四段线均短于旧顶点容差 0.025 mm，合并端点会跳过真实转角。核对连续五个内角约为 163.22°、146.07°、146.47°、146.03°、163.21°。现在先规范线段方向和次序，再把局部匹配半径限制在相邻合并线段长度的三分之一以内。新镜像完整复跑后，原板及两种等价副本均为 100，S1 仍为 PASS。扩展历史报告保留 94。另测有 0.02 mm 短边的直角仍扣 2 分。

[BLE 逐题记录](ble.json)含原板及各副本哈希、测量结果、命中规则和来源运行 ID。105 个编辑仅覆盖上述设计和操作，无法据此推断任意 PCB 的误判率。

## 复验

按 [runtime 说明](../../runtime/README.md) 准备依赖并从本提交构建判分镜像。复跑需有两次原始运行的受控留存板及上游 Git 缓存。本仓库不随报告重新分发候选板。脚本先验证题面、提示词和候选板哈希，再以当前完整参考清单判分。输出目录须为新目录。

```sh
python3 scripts/ble_rejudge.py \
  --sol-jobs "$SOL_JOBS" --extension-jobs "$ASTRA_EXT_JOBS" \
  --s1-cache "$MAIN_GIT_CACHE" --extension-cache "$EXT_GIT_CACHE" \
  --judge-image nutpcb-judge:kicad-9.0.9 --workers 4 --output /tmp/nutpcb-ble
```

无留存板时，可运行 `python3 -m unittest discover -s tests -p 'test_ble_rejudge.py'`，检查公开记录、编辑逻辑和合成几何。定点原板复验另需设置 `NUTPCB_SOL_REPLAY`（Sol jobs 目录）、`NUTPCB_PAD_REPLAY`（含 export/git 缓存的目录）及 `NUTPCB_PAD_IMAGE`（判分镜像）。
