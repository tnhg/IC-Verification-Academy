# 第七轮覆盖率与断言工程筛选

2026-12-30（UTC+8）。[GitHub 查询记录](coverage-search.json) 含 11 次查询、48 个返回条目，按仓库全名忽略大小写去重后 40 个。[快照清单](coverage-snapshots.json) 保存其中 19 个 ZIP 的提交 SHA、原始包 SHA-256、文件数量及根目录许可标识，另列 GitLab 的 10 次公开项目检索、42 个条目和两个静态快照。GitLab 按命名空间去重后有 41 个结果。GitHub 和 GitLab 搜索结果分列，跨站镜像未合并。检索命中、静态审查、实跑通过和课程收录分别记录。

## 选择依据

优先能在仿真期间主动比较预期结果、报告未命中场景、对完整输入输出或数据保持进行检查的数字设计。对比既有课程，优先补充真实覆盖计数、种子陷阱和可复现的时序断言。两个实跑对象的构建脚本、测试台、被调用的 RTL 与仿真入口先经审阅。固定 SHA 下载的 ZIP 均与初次审查的每个文件逐字节一致。仿真在独立工作目录运行，无需写入系统或共享依赖。

| 方向 | 结论 |
|---|---|
| [G1974/nmea0183-fpga](https://github.com/G1974/nmea0183-fpga/tree/efe5dc0a90f7a573bba1227a7238025228c12f85) | MIT。选入 NMEA 项目。完整执行上游仿真，见下文 |
| [RivoryxaTechnologies/cocotb-alu-verification](https://github.com/RivoryxaTechnologies/cocotb-alu-verification/tree/f197355b035f60991b5b40a0e1b6504dc4717ae0) | MIT。默认 make 在 Icarus 12.0、cocotb 2.0.1、Python 3.11.9 下通过 2/2。种子 4219，6 条定向、2000 条随机，操作码 0～7 分别命中 267、273、262、236、251、225、255、231 次。测试检查 y，未检查 zero。已有 ALU 专题，本轮留作备选 |
| [JacksonBopp/i2c-target-controller-verification](https://github.com/JacksonBopp/i2c-target-controller-verification) | 候选。目标端控制器、覆盖交叉和变异脚本值得后续审查。上游指定 Docker 流程，变异结论还需区分断言失败与编译失败。本轮未执行 |
| [ali-abdl/uart-verilog-cocotb](https://github.com/ali-abdl/uart-verilog-cocotb)、[amosjebastin-j/systolic-array-dv](https://github.com/amosjebastin-j/systolic-array-dv)、[angelinemalarvizhi/picorv32-rvfi-verification](https://github.com/angelinemalarvizhi/picorv32-rvfi-verification) | 分别涉及 UART 断言、矩阵运算和 RVFI 对照。既有课程已含相近对象，暂未复跑这些仓库 |
| [HannaBeshoy/tablet-bottling-verification](https://github.com/HannaBeshoy/tablet-bottling-verification)、[prajwal0718/Functional-Coverage](https://github.com/prajwal0718/Functional-Coverage) | 前者 sim/smoke.sh 只编译。后者归档未找到自动回归脚本。未依据编译成功或已有截图认定覆盖通过 |
| [google/rtl-coverage-closure](https://github.com/google/rtl-coverage-closure)、[omni-ar/nikasha](https://github.com/omni-ar/nikasha) | 偏工具或框架，本轮专注能直接追踪到 DUT 和检查器的单一小型工程 |
| [GitLab functional-coverage-example](https://gitlab.com/Elpra/fpga-verification-days-2020-examples/functional-coverage-example/-/tree/bc774317eda8c236e683f7a1509e3417b5a0e79d)、[GitLab tassili-dv-demo](https://gitlab.com/khelilsoft/tassili-dv-demo/-/tree/105cea68520f559419a3b4b8e145484b749d54f0) | API 许可字段为空，两个 ZIP 分别有 5 个、15 个文件，未发现明确的再分发许可。未执行或收录 |

其他快照仅供候选去重和后续筛选。顶层许可字段不能代替对依赖与随附文件的许可审查。

## NMEA 实测与失败记录

上游仿真使用 7 个 RTL 文件和 3 个验证文件，借助绑定的 13 条 SVA、状态与解码及输出语句三条对照链路、生成器的 22 个激励桶做检查。原版 Makefile 的 test、test_ovf 和 regress 靠搜索 TEST PASSED 来判定成功，wave 直接运行。平台再核对各轮统计、结束标志、命令退出码和波形摘要，对非预期诊断直接拒收。

1. 初试 Verilator 5.054。上游严格 lint 对 FPGA 顶层的 por_cnt、key_meta、key_s、rst 给出 4 条 PROCASSINIT 并退出。5.054 不能作为原样全流程通过版本。另行执行的 test、test_ovf、regress 和 wave 均有成功判词。工具链起初还出现 pthread 链接依赖和 GCC 9 不支持协程的问题，均保留了初试日志。
2. 用 [Ubuntu 24.04 的 Verilator 5.020](https://packages.ubuntu.com/noble/verilator) 和本地解压的 GCC 10.5 复现上游 sim 任务。原样执行 make -C sim lint、test N=2000、test_ovf、regress，另运行 wave。未改上游参数或压低告警等级。主测 22/22，溢出场景预期丢弃 102 条，短波形 14/22，短测原本不设覆盖门槛。未执行 FPGA 构建与硬件烧录。
3. 观察到原始回归参数虽为 1～8，22 项覆盖计数只有一种分布。补充 +verilator+seed+N 后，八轮各 1000 条随机的计数分布互不相同，全部通过。仅据直方图不能证明随机序列相互独立。
4. 额外检验覆盖门槛。用同一仿真程序和上游原始 Makefile 执行 make -C sim test N=500 ERR=0 SEED=7，502 条有效语句都转发了。由于关闭错误激励，七类注错选择计数全部为零。唯一错误是 7 coverage bins not hit，Make 返回 2。该实验只验证覆盖门槛会拒绝缺少测试的场景，不计通过。
5. 平台附加 26 拍 FIFO 独立检查与数据保持 SVA。首次尝试直接删除 ready 条件使端口未被使用，触发严格 lint，不计为检出。正式注错把 && 换成 ||，编译通过，tick=5 出现有效数据从 A1 变成 B2，断言按预期停止。首版平台诊断解析曾把原版构建参数 -Wno-fatal 当成报错，修正为识别真实诊断。Windows 挂载盘还曾触发 GNU Make 的时间偏差告警，未将该次构建视为通过。正式重跑在 WSL 的独立 Linux 临时目录完成。

[原始和平台追加的区别](../../labs/nmea/README.md)、[正常回归](../../labs/nmea/logs/nmea.log) 与 [故障证据](../../labs/nmea/logs/nmea.fault.log) 共同说明 11 项计分口径。原版 8 轮和波形保留为强制证据，不与补充种子重复计分。
