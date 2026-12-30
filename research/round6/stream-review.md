# 第六轮 AXI4-Stream 工程筛选

2026-12-30（UTC+8）。[GitHub 查询名单](stream-search.json) 保留 6 组仓库查询、46 条结果，按仓库名不分大小写去重得 40 个。[快照清单](stream-snapshots.json) 记录 17 份 GitHub ZIP 的版本和摘要，另含 14 组 GitLab 搜索与 4 个目录树检查。检索范围包括宽度转换、寄存器切片、FIFO 和弹性缓冲。候选阶段只存元数据供汇总，不把搜索命中当作完整回归通过。

## 取舍

| 线索 | 结论 |
|---|---|
| [bard0-design/fpga_agentic_axi4s_example](https://github.com/bard0-design/fpga_agentic_axi4s_example/tree/bad87a1334f76388d01ba25a3288b7b6f4b7fa4a) | 有检查器和规格，README 明确说明转换器只提供接口供学生实现，故不作为完整设计收录 |
| [MasterPlayer/axis_register](https://github.com/MasterPlayer/axis_register)、[bmartini/skid-buffer](https://github.com/bmartini/skid-buffer)、[felipx/pipeline_skid_buffer](https://github.com/felipx/pipeline_skid_buffer) | 归档里未找到独立可执行的上游自检测试台 |
| [Mahdi-Qanbari/vhdl-axis-fifo-cocotb](https://github.com/Mahdi-Qanbari/vhdl-axis-fifo-cocotb) | 包含 VHDL-2008、GHDL、记分板和注错脚本。留作后续 VHDL 专题，未实跑 |
| [aignacio/skid_buffer](https://github.com/aignacio/skid_buffer)、[billdmar/fifo-verification-suite](https://github.com/billdmar/fifo-verification-suite) | 保留为后续流控、形式验证候选。本次优先覆盖非整数倍变宽、尾拍判定与完整回归 |
| [GitLab progranalog/axisfifo](https://gitlab.com/progranalog/axisfifo) | 主要是软件驱动和 C 例程。目录中没找到本课所需 RTL 验证工程 |
| [GitLab suoglu/axis-split](https://gitlab.com/suoglu/axis-split)、[vanbwodonk/axi4-stream-learning](https://gitlab.com/vanbwodonk/axi4-stream-learning)、[shariethernet/RPHAX](https://gitlab.com/shariethernet/RPHAX) | 前两项与第五轮重复，分别偏波形激励和 FPGA 工程交付。第三项包含板级示例，未确认独立宽度转换回归 |

GitLab 的宽度关键字还命中字符转换等软件项目。Codeberg 的网页检索受 robots.txt 限制。这里未合并这些结果与 GitHub 仓库数。

## 实跑后准入一项

[omar1405/axis-stream-blocks](https://github.com/omar1405/axis-stream-blocks/tree/f3f0aed19ed270cf4d4f6b8a2124d79e7053aed1) 保留 MIT 许可和原始 53 份文件。初筛归档是 HEAD 路径，按完整提交重新下载后逐文件一致。两种 ZIP 根目录名不同，各自的摘要列在快照清单。执行前检查 Makefile、脚本及模型的依赖、模拟器调用和 HDL 文件访问，运行于一次性工作副本。限 5 个并发任务，原始设计、原测试台与测试枚举不改。

- `make test` 和 `make all` 分别完成同一套 1255 个上游测试，共 204 个不同构建。归档保留每次模拟器调用的退出码和结果。两次完整仿真的结果明细经排序后与首轮一致。
- Verilator 4.038 不支持上游 UNUSEDPARAM 指令。用固定 5.054 执行上游 68 组静态检查，通过。另运行 CI 的 PPA 表格一致性检查，未另行运行可选综合、厂商实现和板级测试。
- 独立字节记分板覆盖双包、4→3 与 3→5 两组包长扫描、背压复位。注错后在第 5 拍观察到错误掩码，第 7 拍握手时报错。对临时记录单独篡改计数、时序、结果、退出码等 15 个反例，全部被拒绝。
- 正常验收按 1255 加 4 等于 1259 项。重复运行、静态检查、注错和反例均不重复计入。详见[实验复跑和边界](../../labs/axiswide/README.md)。
