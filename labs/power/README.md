# 电源域启动与限时应答

一块可以单独供电的电路叫电源域。控制器需要确认供电稳定、时钟可用、复位结束，最后才解除与其他电路间的隔离。这个实验先让三次应答都恰好在最后一个允许的上升沿到达，再错过一次应答，看看控制器何时应该进入故障状态。

## 准备和运行

以下命令从平台根目录执行。Windows 入口自动使用 WSL Ubuntu-20.04。Linux 可直接执行 Python 命令。实测环境为 x86-64、Python 3.8、GNU Make、dpkg-deb、binutils、libc 开发文件及允许执行文件的 /tmp。首次准备还用到 curl、tar、libreadline.so.8、libzstd.so.1 和网络。

已有以下三套缓存可跳过准备。缓存均在平台内部，无需全局安装。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/apbtimer/extras.py
python labs/nmea/runtime.py
```

- [newrtl](../newrtl/README.md) 提供 Icarus Verilog 12.0 及运行库。Linux 首行改为 `bash labs/newrtl/setup.sh`。此共用脚本还准备其他实验需要的 Python 和 cocotb。
- [apbtimer 的 8 个包](../apbtimer/packages.json) 提供 Debian Yosys 0.52-2、ABC 和依赖。缓存位置为 `labs/apbtimer/.runs/packages`。
- [nmea 的 6 个包](../nmea/packages.json) 提供 Verilator 5.020、G++ 10.5.0 和依赖。缓存位置为 `labs/nmea/.runs/packages`。仅复跑故障组时只需这套缓存。

两组便携工具均先校验包长度和 SHA-256，再解包到各自独立的临时目录。运行命令如下。

```powershell
python labs/power/run.py power
python labs/power/run.py power --fault
python labs/power/audit.py
```

正常组执行原始 `make test` 和 `make synth`，再执行四项独立检查。故障组只编译带指定错误的临时副本和并发断言。预期仿真子进程因断言终止，记录 `EXIT -6`，只有匹配指定时刻、状态、断言名、完整采样和退出码，外层程序才返回 0 并打印 `DETECTED power`。复跑产物在 `labs/power/.runs/`，不会覆盖 [正常日志](logs/power.log)、[故障日志](logs/power.fault.log) 或 [组合记录](logs/transitions.txt)。最后一条离线审核命令仅需平台文件和 Python 3.8 或更高版本。

## 读懂第一轮启动

`TRACE` 在下降沿驱动后、对应上升沿之前取样。`AFTER` 在同一个上升沿的寄存器更新后取样。tick 是本实验从 0 开始的编号。`limit` 为原始 cfg_timeout，实际窗口最少 2 拍。`pg、ck、rd` 分别代表 power_good、clock_ok 和 reset_done。等待窗口从进入相应状态后的下一个上升沿开始。

| 状态编号 | 等待或动作 | 外部 fault 为 0 时的 pe ce rel iso ready |
|---|---|---|
| 0 OFF | 等待启动请求 | 0 0 0 1 0 |
| 1 POWERING | 供电使能，等待 pg | 1 0 0 1 0 |
| 2 CLOCKING | 时钟使能，等待 ck | 1 1 0 1 0 |
| 3 RELEASE | 释放低有效复位，等待 rd | 1 1 1 1 0 |
| 4 RUN | 解除隔离并允许使用 | 1 1 1 0 1 |
| 5 SHUTDOWN | 关闭使能，等待关机请求撤回 | 0 0 0 1 0 |
| 6 FAULT | 保持隔离，等待外部故障消失及清错 | 0 0 0 1 0 |

`pe、ce、rel、iso` 对应 power_enable、clock_enable、reset_release_n、isolate。rel=1 表示已解除复位，iso=1 表示依旧隔离。`latched` 为锁存故障，`events` 为累计故障事件数。对照 [上游 RTL](vendor/power/rtl/power_island_fsm.sv) 与 [时间线测试台](timeline.sv) 观察下列节点。

1. 第 1 拍沿后进入 POWERING。第 2、3、4 拍依次是等待窗口的第 1、2、3 次机会。第 4 拍 pg=1，应答分支优先于超时分支，沿后进入 CLOCKING。之后每个阶段从头计时，第 7、10 拍分别收到 ck 和 rd，最终进入 RUN。
2. 第 12 拍外部 fault 与关机、清错同到。沿前状态依旧是 RUN，组合输出已关闭使能并隔离，沿后才进入 FAULT 并记下事件 1。第 13 拍故障仍在，不能清除。第 14 拍清错回到 OFF，累计事件数仍为 1。
3. 第 15 拍重启，此后 3 拍都未等到 pg，第 18 拍沿后正确进入 FAULT，累计事件数到 2。第 19 拍清错。最后启动一次，经 RUN、SHUTDOWN 回到 OFF。

## 真正触发一次时序断言

`pg_progress` 的前提是当前处于 POWERING、有 power_good，且没有外部故障和关机请求。这里使用 `|=>` 做非重叠蕴含。第 4 拍上升沿采到前提为真，第 5 拍上升沿才检查状态是否为 CLOCKING。第 4 拍的 AFTER 已经能看到状态寄存器更新，两者相隔一次采样。

故障副本只在前述应答分支增加 `phase_timer < timeout_limit - 1'b1` 条件，误拒绝准时应答。故障日志里，TRACE 第 4 拍仍正常，AFTER 第 4 拍已进入 FAULT。第 5 拍上升沿 `pg_progress` 报出 `ACK_LOST tick=5 expected=2 got=6`，没有第 5 拍沿后记录。

六条并发断言由 Verilator 使用 `--assert` 编译执行。检查从唯一一次初始复位释放的第 1 拍启用。测试台逐项统计沿前稳定的前件条件，正常依次为 pg=2、ck=2、rd=2、mask=2、fault=1、clear=2。它们分别观察三类应答、外部故障即时屏蔽、新故障登记、清错恢复。这里的 mask 用 `|->` 在同一次采样检查。两个时钟沿之间的响应另用 Icarus 定向测试。前件次数用于发现根本没触发条件的测试，不能等同于断言覆盖率或形式证明。

## 另三项独立检查

- [deadline.sv](deadline.sv) 检查配置 0、1、2、3、4、255、256、32768、65535，三个等待阶段分别让应答提前一拍、正好准时、晚一拍。共 81 组，54 个合法场景都能前进，27 个迟到场景都超时且不能靠迟到应答清错。每个前置阶段也用满窗口，总计检查 1,779,048 个上升沿，包含复位和启动。
- [interlock.sv](interlock.sv) 在相邻上升沿之间给 fault 短脉冲，看到立即隔离，撤去后恢复，事件计数不变。再让高电平越过两个上升沿，只登记一个事件。最后在两个上升沿之间拉低 rst_n，验证异步复位可以直接清空寄存器。若系统要求捕获任意短故障脉冲，当前数字接口需要上游延长或另行锁存信号。
- [matrix.sv](matrix.sv) 在 7 个状态各测 128 个输入掩码，在三个等待阶段的最后一拍再各测 128 个，合计 1,280 个独立实验，观察到 23 个起止状态对。组合记录按空格依次给出起始状态、最后一拍标志、7 位输入、沿前的 5 位输出和 latched、events，再给沿后的状态、5 位输出、latched、events。7 位输入从左到右为 on、off、pg、ck、rd、fault、clear，5 位输出按上表顺序。每行独立预置，不能串成一条波形。[Python 预测器](checks.py) 用端口和边界条件逐行复核。对同时请求开关机等上游文字未详述的输入组合，记录的是该版本的行为。

## 来源和限制

[固定提交](https://github.com/vrctsssundaram/power-island-sequencer/tree/06d3d91d7b47a9cf04c588584b5c143ec414e211) 的 11 个文件完整保留在 `vendor/power`，作者 Sundaram S S，采用 [MIT 许可](vendor/power/LICENSE)。见 [来源摘要](source.json) 和 [实验摘要](evidence.json)。上游 `docs/RESULTS.md` 是较早提交 5635c9e 的报告。本次原样执行固定版本的 [CI 目标](vendor/power/.github/workflows/rtl.yml)，通用综合得到 651 个单元，两次 CHECK 均为 0 问题。正常组实测开始于 UTC 2026 年 12 月 29 日 19 时 14 分，对应北京时间 12 月 30 日 03 时 14 分。

按上游自检加 4 项独立测试计 5 项通过。综合、故障组与每条断言均不重复计分。输入应答假设已同步到控制时钟域。实验限数字 RTL 仿真和通用综合，未验证实际电压变化、时钟物理门控、跨时钟同步器、亚稳态、UPF 电源网络或实物时序。
