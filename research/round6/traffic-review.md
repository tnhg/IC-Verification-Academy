# 第六轮入门项目筛选 · 交通灯与短时序电路

2026 年 12 月 30 日（本机日期）使用 GitHub 仓库检索，围绕按键消抖、交通灯、脉冲同步、串并转换和移位寄存器发出 15 组查询。每组至多取 30 项，合计 98 条结果、91 个不同仓库名。这一数量未合并派生仓库和近似实现。查询和名单见 [检索记录](traffic-search.json)。

从中下载 37 个公开 ZIP 快照，核对归档注释中的提交号，初筛许可文件、测试文件和自检代码。详见[快照记录](traffic-snapshots.json)。其中的测试文件列表由文件名筛选，每项至多记录 8 个路径，只作为人工复核线索。下表除录取项外为静态审阅，未把没有运行过的候选记作测试失败。

| 候选 | 审阅依据与本轮处理 |
| --- | --- |
| [saiv9/Traffic-Light-Controller-Verilog](https://github.com/saiv9/Traffic-Light-Controller-Verilog/tree/277729f348e749a46e6ce79f2bcaea2b67af4a09) | MIT，14 个文件。逐拍四态比较，失败和超时均触发 fatal。带验证计划、脚本、VCD 和波形渲染。时长可调，两段全红的输出相同而后继状态不同，适合讲解为什么要验证先后顺序。实跑通过，选用。 |
| [tawfeek202/FSM-Based-Switch-Debouncer](https://github.com/tawfeek202/FSM-Based-Switch-Debouncer/tree/1cd069c3df1bbe1b0a64026842e946fd796b876e) | tb_Debouncer.v 模拟按下和松开时的毛刺，末尾使用 $stop，没有按时核对去抖后输出的断言。保留为激励阅读材料候选。 |
| [vohoangnguyennnn/traffic-light-controller](https://github.com/vohoangnguyennnn/traffic-light-controller/tree/169952d58b6c3cdb78437b97912adc17db8e1d75) | 测试台有无效灯色检查。本轮更需要逐段核对两组输出和各段持续时间的案例。 |
| [frhnbadar/traffic_light_fsm](https://github.com/frhnbadar/traffic_light_fsm/tree/8664a9fce292882855533aa789bdfdecb1e0a7e9) | 有立即断言、覆盖计数和完整说明。Makefile 依赖 Questa。测试台在上升沿用阻塞赋值释放复位，与同步 RTL 的采样同处一个调度区域，有竞态风险。 |
| [snehulmistry/PISO](https://github.com/snehulmistry/PISO/tree/e7058dec3598daeef3eb0c0cd9f03afc7506b052) | 测试台通过 $monitor 显示移位过程，没有自动逐位对照。 |
| [yasemin232/SerialtoParallelConverter](https://github.com/yasemin232/SerialtoParallelConverter/tree/6a2db2f7d37e09aa808da2ede7bef06eb14bc117) | 有带期望数据的自动比较，值得保留为后续串并转换方向候选，尚未做动态准入。 |

## 录取依据

对目标再次按完整提交号下载归档，与首次 HEAD 快照中的 14 个文件逐字节核对。两种归档顶层目录名不同，提交号和文件内容完全一致。教学包 source.json 保存提交号 ZIP 及各文件 SHA256，vendor/traffic 保留全部上游文件与许可。

WSL Ubuntu 20.04 + Icarus 12.0 下，上游唯一测试台原样通过 14 次阶段内采样，并检查复位及返回起点。脚本 scripts/run_sim.sh 在隔离依赖目录中原样运行通过，重新生成的 VCD 去除日期后与仓库提交的 VCD 一致。Matplotlib 仅供渲染，不需要修改系统 Python。上游 -Wall 对无时间单位的 RTL 产生一条已知警告，该模块不含延时，所有延时由声明 1 ns / 1 ps 的测试台控制。没有执行发布、提交或推送步骤。

五组独立端口检查以相位位置预测灯色，覆盖三个完整周期以及一轮中全部 80 个可能的复位位置（五组之和）。跳过首次全红阶段的故障在 77 ns 被上游和独立探针同时发现。12 个证据损坏样例均被日志核对逻辑拒绝。上游测试与五组独立检查合计 6 项，重复渲染及负例不重复计入。
