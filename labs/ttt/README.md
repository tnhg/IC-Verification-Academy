# 从一手井字棋读懂计分板

在第 48 笔定向操作之前，X 占据 2 和 4，O 占据 0 和 1。接下来 X 走 6。先预测赢家和轮次，再比较 [正常监视器记录](logs/directed.mon) 与 [注错记录](logs/directed.fault.mon) 的最后一行。

## 运行

在项目根目录执行。使用 Python 3.10 及以上版本。实测环境为 Windows、Vivado XSim 2023.2、工具自带的 UVM 1.2。复跑需要 PATH 可找到 xvlog、xelab 和 xsim。离线核验只用 Python 标准库。

```text
python labs/ttt/audit.py
python labs/ttt/run.py ttt
python labs/ttt/run.py ttt --fault
python labs/ttt/run.py ttt --matrix
```

普通复跑要分别展开三个原版顶层和一个独立探针。注错矩阵每种故障重新编译、展开一次，在相同快照上复跑两套序列。默认串行，可用 `--matrix --jobs 2` 并行处理两份临时副本。新日志在 `labs/ttt/.build/`，归档保存在 `logs/`。正常通过输出 `PASS ttt`，检测到预期故障后输出 `DETECTED ttt`。编译错误、计数不符、超时、错误位置不对、没有完成都不会输出通过标志。

## 怎样读第一条记录

九格从左上到右下逐行编号 0 至 8。位图最右边为格子 0。黑色或白色并非接口含义，X 先手，下面的数字完全按信号解释。

| 字段 | 观察方法 |
|---|---|
| pos、new_game | 新开局优先。new_game 为 1 时忽略位置，清空双方棋子并交给 X。 |
| x、o | 两个 9 位占用图，正常情况下没有重叠。x=000010000 代表 X 占据格子 4。 |
| turn | 0 对应 X，1 对应 O。合法落子后换手，若该步导致终局则保持。 |
| winner、over | 0 表示对局继续，1 为 X 胜，2 为 O 胜，3 为平局。后三种情况 over 均为 1。 |
| illegal | 越界、占用、终局后再落子都会拉高，棋面保持。下一拍空闲时清零。 |

[驱动器](vendor/ttt/tb/ttt_pkg.sv#L66) 先记录 DRV，再等下降沿驱动。首条命令在 25 ns 打印，在 30 ns 驱动，35 ns 上升沿由 DUT 接收。[监视器](vendor/ttt/tb/ttt_pkg.sv#L96) 在这个上升沿记下输入，等到 40 ns 下降沿读取六个输出。MON 中的 @40000 以 ps 为单位。测试台在上升沿释放初始复位，同一时隙内的执行顺序不宜用作采样依据。它到下一下降沿才驱动首笔操作，平台自己的复位探针额外选择了远离采样沿的释放时刻。

[原版计分板](vendor/ttt/tb/ttt_pkg.sv#L195) 用位置和新开局标志更新模型，比较六个字段。若同一笔有三个字段不符，只记一次 mismatch。独立核验脚本 [score.py](score.py) 从 DRV 与 MON 重建序列，按行、列和对角线检查是否获胜，逐笔核对错误内容、时间、UVM 汇总、八格统计以及覆盖点。只有退出码为零且正向证据齐全才通过。

## 六项正向测试

| 上游目标或平台探针 | 计数 | 实测 |
|---|---:|---|
| 纯 SV ttt_sanity | 23 个比较 | 23/23 |
| ttt_one_move_test | 2 笔 | 0 错，覆盖 28.0% |
| ttt_directed_test | 48 笔 | 0 错，覆盖 95.6% |
| ttt_random_test | 500 笔 | 0 错，覆盖 91.7% |
| ttt_all_test | 548 笔 | 0 错，覆盖 100.0% |
| 独立 board_scan | 679274 次六字段比较 | 无差异 |

[上游日志](logs/ttt.log) 包含 1098 次 UVM 检查，有重复场景。上游 hello_test 只确认工具链启动，不能当成 DUT 验证。组合序列有自己的随机流，先走完整定向序列，接着发 500 笔随机操作，不应把两段单测日志直接拼接。

[功能覆盖](vendor/ttt/tb/ttt_pkg.sv#L235) 取六项覆盖率的等权平均。依次是位置、是否清盘、赢家、非法标志、位置与非法的交叉、赢家与非法的交叉。满分所需格数分别为 10、2、4、2、19、8。定向测试仅位置与非法的交叉为 14/19，其余满格，算得 (5 + 14/19) / 6 ≈ 95.6%。组合测试全部命中，也没有专门区分八条获胜线。

## 独立探针的范围

[probe.py](probe.py) 从空棋面按广度优先遍历合法落子路径，第一次到达每种棋面时保留一条前缀。终局后停止扩展。共 5478 个棋面，其中未结束 4520，X 胜 626，O 胜 316，平局 16。每个棋面还可以输入 15 得到同一棋面且 illegal=1，因此一共核对 10956 个可见状态。

[probe.sv](probe.sv) 通过引脚清盘并重放前缀，从不写入内部寄存器。每个状态各试 16 个候选落子、1 个空拍、1 次清盘、1 次同时清盘与请求落在中心、1 次异步复位。复位分支额外检查时钟到来前就清空、复位期间持续清空以及解除后首笔被接收。每次操作后再加空拍检查非法脉冲恢复。

[实测日志](logs/probe.log) 中 219120 次到达、同样多的操作和恢复比较、每个复位分支多两次比较、开头两次比较，合计 219120 × 3 + 10956 × 2 + 2 = 679274。对二值合法可达棋面覆盖全部 16 个有效请求位置。空拍与清盘使用代表性位置。没有枚举所有无效输入组合、X/Z 或门级时序。

## 九个受控故障

同一默认种子与同一个测试名下，每种故障都和归档正常输入逐笔一致。下表统计错误交易数，一次早期状态出错可能导致很多后续交易不匹配。

| 变体 | 定向 48 笔 | 随机 500 笔 |
|---|---:|---:|
| [移除占用判断](logs/mutations/occupied_check_removed.log) | 4 | 329 |
| [拒绝格子 8](logs/mutations/square_8_rejected.log) | 6 | 213 |
| [终局后继续落子](logs/mutations/moves_after_game_over.log) | 2 | 114 |
| [把平局判为 O 胜](logs/mutations/draw_winner_wrong.log) | 2 | 0 |
| [不识别平局](logs/mutations/draw_never_detected.log) | 2 | 0 |
| [X 获胜后仍换手](logs/mutations/turn_flips_after_x_win.log) | 4 | 42 |
| [新局保留原轮次](logs/mutations/new_game_keeps_turn.log) | 31 | 266 |
| [漏判反对角线](logs/ttt.fault.log) | 1 | 0 |
| [终局后落子不报非法](logs/mutations/illegal_not_flagged_after_game_over.log) | 3 | 163 |

18 个计数与[上游注错表](vendor/ttt/docs/MUTATION.md)一致。定向检测 9/9，随机检测 6/9。反对角线用例在 980 ns 的第 48 笔报告 turn 实测 1 应为 0、winner 实测 0 应为 1、game_over 实测 0 应为 1。随机通过只表示这串固定输入没有暴露缺陷。

另有一处仅在“拒绝格子 8”的故障版本中发现的覆盖统计差异。XSim 打印 78.9% 和 91.7%，独立脚本严格排除非落子事件后得到 78.1% 和 90.8%，差值均与一个位置交叉格相当。原版 cp_pos 带有 `iff (!ng)`，x_pos_ill 交叉本身未写这个门控。现有日志无法证明仿真器内部如何计入这一格。两种口径均保留并核对。负例是否检出由逐笔实测差异及 SCB 诊断决定。正常四组的两种口径均一致。

## 来源和运行边界

- [上游代码及文档](https://github.com/NnennaN123/uvm-tictactoe-verification/tree/9ece07f4ea9d29547b73c478fb0d2c473f242120) 按 [MIT](vendor/ttt/LICENSE) 许可完整保存 18 个文件。提交与每个文件的 SHA-256 见 [source.json](source.json)。原版 docs/SPEC.md 是空文件，不能作为独立规格证据。课程规则取自 [RTL 端口注释](vendor/ttt/rtl/ttt_engine.sv#L1)、原版测试和本地可观察结果。
- 上游 sim.sh 使用固定的 Windows 位置和工具安装路径。平台按其 filelist.f、顶层名、测试名逐一调用 XSim，通过参数文件传入 UVM_TESTNAME，避免批处理按等号拆分，限制展开线程为 4。上游 tools/mutate.py 只读取常量表，每次只修改独立临时副本。原工程、原来的 9 个变换和激励保持原样。日志仅标准化换行并移除本机路径，保留工具诊断与时间。
- 展开时的 XSIM 43-4468 来自工具预编译 UVM 包对宽 randc 的处理。此工程用户代码仅使用 rand 和 dist，不依赖 randc。这里的执行结果适用于所测工具及默认种子。切换工具或种子后应重新核对序列、覆盖与检测数。
- 平台编写了目录外层的中文说明、运行脚本、棋面模型、引脚探针与审计。仅 vendor/ttt 是上游快照。正常与故障记录的完整性清单见 [evidence.json](evidence.json)。
