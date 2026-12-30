# 第八轮外设工程筛选

本轮在 2026-12-30（UTC+8）核对了 APB 定时器、计时与 PWM 组合外设、I²C 目标端等候选。[GitHub 名单](bus-search.json) 含 15 组查询、48 个返回条目，仓库全名忽略大小写去重后为 47 个。其中有验证工具库和多个衍生仓库，不能视作 47 个独立验证设计。[快照记录](bus-snapshots.json) 包含 22 个 GitHub ZIP 的提交号、归档 SHA-256、文件数及顶层许可线索。另有 GitLab 的 10 组公开项目查询、7 个唯一命名空间和 3 次项目目录核对。

## 选择及边界

选中 [Nitishkumar-eng/AXI4-Lite-to-APB4-SoC-Subsystem](https://github.com/Nitishkumar-eng/AXI4-Lite-to-APB4-SoC-Subsystem/tree/d8a7f568b86a8aa46c794984ba4a63c55e11cc16)。本轮教学围绕周期寄存器的写入何时影响倒计时、读到的计数快照如何跨越总线暂停、复位中止请求后怎样对账。已有项目涵盖总线桥和单独的 GPIO，本实验把真实定时器状态与总线的各个阶段对齐。

- 20 个上游原件完整保留。核对 MIT 许可、固定提交及归档逐文件摘要。审查 Makefile、CI、RTL、测试台和 Python 脚本后，在隔离目录执行。上游脚本的 clean 目标不参与复跑。生成图形前只移除本次临时副本里的 6 个目标文件。
- 运行 make figures，含 make test，先编译 RTL 和 SystemVerilog 测试台，再用真实 VCD 重建 6 张图，逐张与原件 SHA-256 相同。独立从 DUT 信号重数 7382 个上升沿、337 写、332 读及 1294 拍等待。RAM 的 16 种字节掩码均有实际成交。
- 运行 make synth xc7，采用与上游 CI 一致的 Debian trixie Yosys 0.52-2，通过两项检查。通用综合 5784 个单元，XC7 映射 1205 个单元。以本次统计为准，原件 docs 中另存的 0.71 结果不作本次证据。范围不含布局布线、时序收敛或实板验证。
- 附加定时器探针有 4 项。正常逐拍回放共 31 个采样点，错误加载的副本在 tick=14 提前把 COUNT 写成 5，被独立到期时间预测捕获。另有字节与中断控制、2 种模式乘 18 种周期的边界扫描，以及计数读响应停顿。通过数仅按 1 套原始仿真及 4 项附加检查计。
- 归档可核对 [运行说明](../../labs/apbtimer/README.md)、[原始仿真与附加实验](../../labs/apbtimer/logs/apbtimer.log)、[含两项综合的完整复跑](../../labs/apbtimer/logs/apbtimer.all.log)、[注错检出](../../labs/apbtimer/logs/apbtimer.fault.log)。正常与故障片段均取自实际运行。另在内存中扰动日志进行 21 项拒收检验，改写 APB 计数、错误终止时间、缺失波形图或异常退出等情况均被拒绝。

## 其它候选

| 项目 | 本轮判定 |
|---|---|
| [LXZR-CELL/apb-time-ip](https://github.com/LXZR-CELL/apb-time-ip) | 测试台在第 248 行局部声明 paused_cnt，在作用域外的第 260 行再使用。Icarus 12.0 在展开阶段报告该变量无法绑定，退出 1。未改写上游用例求通过 |
| [DungLe-51/apb-timer-verification](https://github.com/DungLe-51/apb-timer-verification) | 检索时默认分支有计划书，rtl、tb 和 sim 目录均只有 .gitkeep |
| [Longnguyenmai/IP_TIMER](https://github.com/Longnguyenmai/IP_TIMER)、[SatyajitPatra06/APB-timer](https://github.com/SatyajitPatra06/APB-timer)、[sreansh-sudo/apb-timer-verilog](https://github.com/sreansh-sudo/apb-timer-verilog) | 归档未见明确的根目录许可证，未取得可再分发依据 |
| [lehoang2005/APB_Timer_IP](https://github.com/lehoang2005/APB_Timer_IP)、[OpenCoreLabsX/apb-timer-core](https://github.com/OpenCoreLabsX/apb-timer-core)、[vohoangnguyennnn/APB4-ip-framework](https://github.com/vohoangnguyennnn/APB4-ip-framework) | 预设 ModelSim 或 Questa 工作流。现有环境无法直接完整复现，未采用仓库随附输出代替实跑 |
| [Ranjan810/low_power_apb_peripheral](https://github.com/Ranjan810/low_power_apb_peripheral) | 可以另作低功耗对照实验。包含两种 RTL 配置、活动率分析、形式验证和综合，本轮未执行 |
| [krishnaardhapurkar17/mips32-apb-soc-rtl-design-verification](https://github.com/krishnaardhapurkar17/mips32-apb-soc-rtl-design-verification) | 涵盖 CPU、APB、集成系统和软件参考模型，跨度较大。列为系统级验证候选 |
| [GitLab ghostdog705/apb_slave_project](https://gitlab.com/ghostdog705/apb_slave_project)、[milovan_puric/uvm-training-apb-slave-verification](https://gitlab.com/milovan_puric/uvm-training-apb-slave-verification)、[openipmc/bb_i2c_master](https://gitlab.com/openipmc/bb_i2c_master) | 第一项有 RTL 和测试台，未找到明确许可。第二项目录只有报告与说明。第三项是软件模拟时序的 C 驱动 |

其余条目保留检索线索。当前平台已有主从 I²C 与异常应答项目，部分检索命中是同一 cocotb 总线模型的衍生仓库，因此优先补齐不同的定时器场景。
