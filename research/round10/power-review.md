# 电源域握手与限时应答项目复核

北京时间 2026 年 12 月 30 日。目标是让同一个小型工程同时呈现应答优先级、截止拍、故障隔离以及并发断言观察寄存器变化的时刻。

## 检索范围

- [GitHub 连接器记录](power-search.json) 含 24 个查询，50 条命中，按 owner/repo 忽略大小写去重后 46 个名称。查询覆盖看门狗、受限等待、请求与应答、跨时钟握手、背压、仲裁及 SVA。
- [候选归档](power-snapshots.json) 保存 22 个默认分支 ZIP 的提交号、归档 SHA-256、文件数和根目录许可线索。17 份检出 MIT 或 Apache-2.0 文字，只有入选项目完成固定版本复核、全量回归及独立注错。
- Gitee 的 18 次公开项目 API 查询均返回 HTTP 200 和空数组。这只能说明这些请求没有提供候选。GitLab 和 Codeberg 的查询返回 HTTP 429，未计作空命中。另检索到 [OpenCores COP](https://opencores.org/projects/cop)，取源页面超时，未进入源码评估。

## 唯一入选项目

[vrctsssundaram/power-island-sequencer](https://github.com/vrctsssundaram/power-island-sequencer/tree/06d3d91d7b47a9cf04c588584b5c143ec414e211) 使用 [MIT 许可](../../labs/power/vendor/power/LICENSE)。按提交号重新下载，核对两个归档的内部文件路径和全部字节。11 个原件保存在 `vendor/power/`。不同顶层目录名会改变 ZIP 摘要，固定版本见 [source.json](../../labs/power/source.json)。

1. 审查原始 RTL、测试台、Makefile、接口说明和 CI。使用本机 Icarus Verilog 12.0 和 Yosys 0.52，按上游先后执行 `make test`、`make synth`。原始自检通过，通用综合 651 个单元，两次 CHECK 均为 0 问题。
2. 新增 [等待边界扫描](../../labs/power/deadline.sv)。配置取 0、1、2、3、4、255、256、32768、65535，在三个等待阶段分别于期满前一拍、期满当拍、期满后一拍提供应答。81 组共检查 1,779,048 个上升沿，54 个合法场景均推进，27 个过期场景均锁存故障。
3. [沿间故障实验](../../labs/power/interlock.sv) 对照不跨采样边沿的故障脉冲、跨两个上升沿的持续故障和沿间异步复位。[组合实验](../../labs/power/matrix.sv) 保存并由单独的 Python 模型复核 [1,280 个采样场景](../../labs/power/logs/transitions.txt)，覆盖 7 个状态和 3 个截止位置各自的 128 个输入掩码。观察到 23 个不同的起止状态对。
4. [并发断言](../../labs/power/timeline.sv) 用 Verilator 5.020 和 `--assert` 执行。初版测试台因时钟进程和同步读取异步复位触发严格告警。改为专门的时钟生成进程，并在首次释放复位时启用独立检查开关，上游代码和告警选项均保留。六个前件在正常组各命中 2、2、2、2、1、2 次。
5. 临时副本将末拍仍可采纳的 power_good 错误拒绝。第 4 拍沿后首次偏离，第 5 拍 pg_progress 非重叠蕴含检查报出 ACK_LOST，进程以 SIGABRT 终止。只接受已核实的错误原因、时刻、状态与日志。见 [正常日志](../../labs/power/logs/power.log) 与 [故障日志](../../labs/power/logs/power.fault.log)。
6. Windows 和 WSL 离线审核均通过。故意破坏的 15 份日志和 3 份组合记录均未通过语义检查，包含错删 `--assert`、改动前件命中数、漏测最大配置、伪造故障后续拍等。

本实验只按上游自检加四项独立检查计 5 项。覆盖的是指定同步输入与数字逻辑行为，未验证电源物理网络、亚稳态、布线时序或任意输入序列。

## 其他候选的判定

| 候选 | 复核结果 |
|---|---|
| [frhnbadar/watchdog_timer](https://github.com/frhnbadar/watchdog_timer) | MIT，包含随机类、邮箱、记分板和并发断言。按仓库给出的 Icarus 流程执行 make compile，测试台第 38 行参数化类声明处报语法错误，退出 2。未改变上游流程求通过 |
| [Neehu-jasmine/handshake-watchdog-rtl](https://github.com/Neehu-jasmine/handshake-watchdog-rtl) | 有超时与恢复的打印式判断，README 采用 Vivado。作为独立看门狗候选保留 |
| [sindhelohitaksh/fsm-seq-handshake](https://github.com/sindhelohitaksh/fsm-seq-handshake) | 有自检和变异测试目标。序列检测部分与既有项目交叠，可另行审核握手时长练习 |
| [lontimenosee/axi4-full-timeout-checker](https://github.com/lontimenosee/axi4-full-timeout-checker)、[Vindhyad2705/Watchdog-Timer-APB-SystemVerilog](https://github.com/Vindhyad2705/Watchdog-Timer-APB-SystemVerilog)、[swathika0401/apb-watchdog-timer-systemverilog](https://github.com/swathika0401/apb-watchdog-timer-systemverilog) | 归档有测试和设计代码，未发现明确的根目录许可，未取得再分发依据 |
| [shalan/MS_WDT32](https://github.com/shalan/MS_WDT32)、[efabless/EF_WDT32](https://github.com/efabless/EF_WDT32) | Apache-2.0，归档含外设 RTL，未找到配套独立自检入口 |
| [NguyenDinhNhatNguyen/uvm-cdc-async](https://github.com/NguyenDinhNhatNguyen/uvm-cdc-async) | 有异步 FIFO 与握手实验及故障副本，脚本面向 Questa。待匹配验证环境再复核 |
| [luay-bh/fifo-arbiter-formal](https://github.com/luay-bh/fifo-arbiter-formal)、[hjsanjana/gpu-warp-scheduler-sva](https://github.com/hjsanjana/gpu-warp-scheduler-sva) | 前者集中在形式验证，后者含多种调度策略和形式反例。值得单独做形式验证与公平性专题 |
| [Nitishkumar-eng/Network-on-Chip-Virtual-Channel-Router](https://github.com/Nitishkumar-eng/Network-on-Chip-Virtual-Channel-Router) | 体系结构和流量分析较丰富，保留为路由器进阶方向 |

其他归档保留版本和来源供后续去重。除选中项目和明确列出的编译失败外，候选均未启动仿真。
