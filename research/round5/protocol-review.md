# 第五轮外设验证工程筛选

2026-12-30（UTC+8）。优先检索 GitLab、Codeberg 和 OpenCores，再补充 GitHub。只分发[查询结果中的仓库名称](protocol-search.json)、[快照元数据](protocol-snapshots.json)和已准入工程的授权源码。候选仓库数、归档数、通过仿真的工程数是三种不同统计。

## 非 GitHub 来源

GitLab 项目检索使用 23 组关键字，每组最多 100 条，按星标降序。接口返回 983 条记录，按项目 ID 去重得 975 个。许多和芯片无关，名称与说明初筛后剩 183 条。查看 11 个仓库的目录树，下载其中 7 份 ZIP，另查一份 AXI-Stream 镜像。未核明同源关系前，镜像不加入 GitHub 独立仓库计数。

| 候选 | 本轮结论 |
|---|---|
| [koral/SD-card-controller](https://gitlab.com/koral/SD-card-controller/-/tree/5ff806a8b00dc06bf545771a2b0ea59317c102d7) | 原脚本面向 ModelSim。用 Icarus 12 尝试编译 13 个测试台，混合语言关键字和模型端口声明造成错误。临时副本为 .v 指定 1364-2005 关键字后，sdModel.v 的端口声明仍有问题，sd_controller_top_tb.sv 第 117 行的 trireg 仍不受支持。该网线负责 SD 命令总线，直接换为普通 wire 会改变释放后的行为。未运行成功，未收录 |
| [suoglu/axis-split](https://gitlab.com/suoglu/axis-split) 和 [suoglu/axi-lite-slave](https://gitlab.com/suoglu/axi-lite-slave) | 找到 RTL 与仿真激励。检查过的测试台缺少确定通过或失败的自动比对，本轮暂缓 |
| [axi-lite-memory](https://gitlab.com/semihalf-fpga-public/axi-lite-memory) 和 [SDRAM_InterfaceDesign_Verilog](https://gitlab.com/rishitborad/SDRAM_InterfaceDesign_Verilog) | 快照未能确认可再分发的明确授权，未执行 |
| [hotwolf/WbXbc](https://gitlab.com/hotwolf/WbXbc) 与 [tanerguven/StreamIF](https://gitlab.com/tanerguven/StreamIF) | 前者偏形式验证，后者没有找到独立自检仿真入口 |
| [alex.forencich/verilog-axis](https://gitlab.com/alex.forencich/verilog-axis) | 归档含 MyHDL 和 cocotb 等多套测试。未完成全部套件，也未据单个模块推断全库通过 |

Codeberg API 在本机出现 TLS 连接问题。[OpenCores 的 Small 1-Wire Master](https://opencores.org/projects/sockit_owm) 和 [One Wire Master](https://opencores.org/projects/onewire) 的 SVN 源码请求超时。连接失败不构成对实现质量的判断。

## GitHub 补充检索

20 组查询返回 84 条，仓库名不分大小写去重得 83 个。检查 20 份完整归档的文件清单，另有一份 MDIO 归档下载超时，未作为有效快照。GitHub 初筛 SHA-256 对应 ZIP 的 HEAD 路径，正式工程重新按提交哈希下载，逐文件核对两份内容一致。ZIP 的根目录名不同会使归档摘要不同。

- diegofa2004/i2s-modules 和 MasterPlayer/axis_i2s_interface 找到了仿真相关文件，未找到本轮所需的一键自检脚本。
- NiranjankumarKatragadda/axis-skid-arbiter-cocotb-vip 对接收包排序后比对，不能据此证明仲裁次序，且与现有轮询课题重叠。
- manutyagi/apb-protocol-verilog 和 ZZAAHID/image-pipeline-axi-stream 保留作后续候选，未实跑，不计入通过数。

## 准入一项

[Nexatiron/AXI4-Lite-Peripheral-Testbench](https://github.com/Nexatiron/AXI4-Lite-Peripheral-Testbench/tree/aa13c1b716692e1709f5e1244eec5aa8639d5d86) 的完整九文件含 MIT 许可、RTL、测试台、协议检查器及 Makefile。审查执行目标后在私有副本运行。Verilator 4.038 不识别 UNUSEDSIGNAL 指令，临时使用固定 Verilator 5.054 后保留源文件与所有 lint 要求。原始 make all、make wave、make clean 通过，三种参数 lint 通过，Yosys 结构检查零问题。

完整上游仿真含 9 组场景，856 项检查通过，零协议错误。新增 3 项独立检查。将定时器优先级反转后，上游第 7 组单项失败，协议错误仍为零，独立探针观察到 tick=3 中断缺失和 tick=4 状态读回错误。另在临时副本中试过缺失场景、非零协议错误、无关报错、截断轨迹、错误中断值、改动源码或证据等 11 个反例，均被拒绝。完整复跑方法与覆盖边界见 [外设实验](../../labs/axigpio/README.md)。
