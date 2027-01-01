# GPT-6.3 Astra · S1 原板重判

**9/9 通过 L1、L2。** [原记录](gpt63-astra-rerun/README.md)保留 8/9。唯一变化是 pico-rgb。原判与重判均使用 KiCad 9.0.9，九份候选板的 SHA-256 均匹配[原跑批记录](gpt63-astra-rerun/benchmark-run.json)。没有重新求解或挑选新板。每题两次独立容器判分一致，比较时只忽略 DRC 执行时间。九题的 DRC、布线指标与 Craft 均未变。L3 未判定，L4 未执行。

## 为什么改判

v0.4.1 用焊盘锚点重建铜面，漏掉了 U1 贴片焊盘的 0.90 mm 偏移。KiCad 原生连通检查没有发现断线。走线端点在真实矩形铜面以内，ADC 深入 0.29 mm，六条 PWM 各深入 0.19 mm。旧连通图把它们算成相隔 0.355 mm 和 0.530 mm。

v0.4.2 用 KiCad 的 `ShapePos(layer)` 读取旋转后的铜面中心，钻孔仍取 `GetPosition()`。连通容差未放宽，同编号焊盘仍按实际接触判断。扩展参考清单锁定非零偏移对应的铜面中心，九题中只有 pico-rgb 的扩展摘要改变。使用新裁判时需从可信题面重建对应清单。原求解的题包与提示词摘要按原版本逐题核对。

[回归测试](../tests/test_pad_copper_center.py)从同一份原板分别删除一段走线，覆盖 `/ADC_VREF`、`/L1_PWM_{R,G,B}` 和 `/L3_PWM_{R,G,B}`。七个副本均未过检，KiCad 各报一处未连接，独立连通图各报对应的一条网。只改焊盘偏移的副本被完整性检查拦截。

## 复核方法

[逐题 JSON](../docs/data/astra-rejudge.json)保留原始输入、候选板和重判参考清单摘要、裁判镜像 ID、逐题门禁与度量。耗时和已知 Token 用量沿用[原跑批](gpt63-astra-rerun/usage.json)，包含缓存读取，不计重判时间。两次判分属于同一次提交。

按[环境说明](../runtime/README.md)准备依赖和镜像。候选板不随仓库分发，完整重放需要持有原归档，每题文件位于 `$ARCHIVE/jobs/<task_id>/candidate.kicad_pcb`。公开的旋转焊盘夹具可独立运行。

```sh
docker build --platform linux/amd64 --network none -f runtime/Dockerfile.judge -t nutpcb-judge:pad-fix .
python -m unittest discover -s tests -p test_integrity_v040.py
NUTPCB_PAD_REPLAY="$ARCHIVE" NUTPCB_PAD_IMAGE=nutpcb-judge:pad-fix \
  python -m unittest discover -s tests -p test_pad_copper_center.py
python scripts/rejudge_astra.py --jobs "$ARCHIVE/jobs" --cache "$ARCHIVE/export/git" \
  --judge-image nutpcb-judge:pad-fix --output rejudge.json
```

每次重建镜像的内容 ID 可能不同。比较时须核实 KiCad 基础镜像、代码版本与依赖，并逐项比对题目、候选板摘要及裁决。
