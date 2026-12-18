# Deliverable 5: Showcase Track 原型报告 — 迷宫电流 (Maze Current PCB)

- **赛道定位**: `Showcase Track`（**只传播、不进主榜计分**）
- **板卡规格**: `80 mm × 80 mm` 双层标准 FR4 (1 oz 铜厚, 0.45 mm 线宽, ≥ 0.45 mm 迷宫墙隔离间隙)
- **核心电路**: `5V IN (J1)` → **11×11 生成树唯一铜箔迷宫路径 (352.9 mm)** → `330 Ω 限流电阻 (R1)` → `终点指示 LED (D1)` → `B.Cu 底层回流 GND`，周围分布 106 段独立铜箔迷宫墙并引出飞针测短路测试点 `TP1 (WALL_SENSE)`。
- **预计物理参数**: 迷宫铜走线直流电阻 ≈ `0.389 Ω`，通 5V 电后 LED 电流 ≈ `9.08 mA`，可直接打样点亮！

## 1. 连通 / 短路 / 可制造性判定结果

| 检验对象 | L1 完整性/拓扑 | L2 KiCad 9.0.9 DRC | L3 电气代理 | 判定结论 |
|---|---|---|---|---|
| **有效迷宫板 (`maze_current_valid.kicad_pcb`)** | `PASS` | `PASS` (err=0, unconn=0) | `PASS` | **PASS（可打板）** |
| **短路对抗变异 (`maze_current_shorted_mutant`)** | `FAIL` | `FAIL` | `FAIL` | **精准拦截短路** (`L1_GEOM_CROSS_NET_SHORT, L2_DRC_TRACKS_CROSSING, E5_HV_CLEARANCE_IPC2221`) |
| **断路对抗变异 (`maze_current_broken_mutant`)** | `FAIL` | `FAIL` | `PASS` | **精准拦截断路** (`L1_NET_DISCONNECTED, L2_DRC_UNCONNECTED`) |

## 2. 可打板交付物清单 (Fab-Ready Files)

- KiCad 9 源文件：`data/showcase_maze/maze_current_valid.kicad_pcb`
- Gerber + Excellon 钻孔打包文件：`data/showcase_maze/maze_current_gerbers.zip`（含 20 个标准制造文件：`maze_current_valid-B_Adhesive.gba, maze_current_valid-B_Courtyard.gbr, maze_current_valid-B_Cu.gbl, maze_current_valid-B_Fab.gbr, maze_current_valid-B_Mask.gbs, maze_current_valid-B_Paste.gbp, maze_current_valid-B_Silkscreen.gbo, maze_current_valid-Edge_Cuts.gm1, maze_current_valid-F_Adhesive.gta, maze_current_valid-F_Courtyard.gbr, maze_current_valid-F_Cu.gtl, maze_current_valid-F_Fab.gbr, maze_current_valid-F_Mask.gts, maze_current_valid-F_Paste.gtp, maze_current_valid-F_Silkscreen.gto, maze_current_valid-Margin.gbr, maze_current_valid-User_Drawings.gbr, maze_current_valid-drl_map.pdf, maze_current_valid-job.gbrjob, maze_current_valid.drl`）
- 矢量与高清预览图：`data/showcase_maze/fab_output/maze_current_valid.svg`、`data/showcase_maze/maze_current_preview.png`
- 冻结 BOM 快照估价：`US$4.63`（2L 80×80mm 标准打样+4 颗元件）
