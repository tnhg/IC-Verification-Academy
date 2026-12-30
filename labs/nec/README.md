# NEC 红外发送器 · 同样长的帧也会错

[Matthew Poh 的固定提交 3d07f7c](https://github.com/matthewpoh-ops/ttgf-ir-remote/tree/3d07f7c786021c629152b09ce5c33f3676368fc2) · [Apache-2.0 原文](vendor/nec/LICENSE) · [完整 22 文件及 SHA-256](source.json) · [上游协议说明](vendor/nec/docs/info.md)

## 先量一位

只看数字引脚。`BUSY` 是发送器占用标志，`ENVELOPE` 是一段闪烁的大致轮廓，`IR_OUT` 是轮廓里面实际变化的数字信号。三者对应 `uo_out[2:0]`。当轮廓为 1 时，`IR_OUT` 仍会有低电平，因为它跟随载波。

2 MHz 时钟的一拍是 0.5 µs。1,125 拍合为一个单位，长 562.5 µs。一个数据位先亮一个单位，之后的静默长度决定数值。一个单位表示 0，三个单位表示 1。发送顺序为地址、地址反码、命令、命令反码，每个字节最低位先发。

第一帧用地址 A5 和命令 3C。第 8 位从第 54,000 拍开始计时，包络在第 55,125 拍落下。反码 5A 的最低位是 0，因此第 56,250 拍应该再次上升。故障版要到第 58,500 拍才上升。

## 实测与计数

- [上游 CI](vendor/nec/.github/workflows/test.yaml) 的测试阶段在 `test/` 内运行 `make clean`、`make`、`python -m cocotb_tools.check_results results.xml`。四项 [cocotb 测试](vendor/nec/test/test.py) 全过。分别检查三组帧解码、载波频率与静默、忙期重触发、发送中途改变地址。原版测试实测载波 38,462 Hz，忙期 108 ms。参见 [CI 日志](logs/nec.log) 与 [四条 xUnit 记录](logs/ci.xml)。
- 按 [上游测试说明](vendor/nec/test/README.md) 再运行 `make -B`。随后只在临时副本将 `test/tb.v` 的波形文件名从 `tb.fst` 改为 `tb.vcd`，运行 `make -B FST=`。两次均为原来四项测试，计数只算一次。[导出日志](logs/formats.log)、[FST 测试结果](logs/force.xml)、[VCD 测试结果](logs/vcd.xml) 可交叉核对。三份 XML 只把本机名称改成 `local`。
- 仿真时检查退出码、全部测试名、种子 26、模拟时长、零跳过、解码结果、波形头和长度。日志记录波形文件长度与 SHA-256。FST 可在复跑后的 `.runs/ci.fst` 和 `.runs/force.fst` 查看。VCD 约 73 MB，在临时目录校验并计算摘要后随临时目录清理。归档保留文本证据。波形头、绝对路径、时间和耗时随运行改变，复跑不要求这些摘要与旧运行相等。
- [独立探针](timeline.sv) 只接收外部引脚。[参考模型](model.py) 依据时间单位拼出整个波形。在两份独立仿真里均使用相同的正常期望，不读取设计内的计数器。上升沿后 1 ns 采样，除初始化外，输入在下降沿更新。每次都检查 432,054 个采样点，含启动前 16 拍、两次完整发送与第三次发送中的同步复位。所有未用输出和输出使能必须为 0，X/Z 直接失败。
- [注错](logs/nec.fault.log) 仅在临时副本把 `src/project.v` 第 95 行取反条件 `bit_count[3]` 改为 `bit_count[3] & bit_count[4]`。地址字段的反码不再取反，命令反码仍正确。所选地址 A5、5A 各有四个 1，错误不会改变 BUSY 总长。第 56,250 拍首次不符，两帧共有 18,000 个采样点发生偏差。测试台收齐证据才调用 `$fatal`。外层脚本仅在仿真以 1 退出且整份故障轨迹匹配时报告 DETECTED。该模式只运行独立探针。
- 本实验只验收仓库自带的完整数字 RTL 仿真。可选 `GATES=yes` 需要先在制版流程得到门级网表，同时准备外部 GF180MCU 模型。仓库未随附这些先决文件，本次没有运行门级、制版、FPGA 或光学实测。激励保证 8 位数据在按键跨过同步链时保持稳定，没有证明多位数据任意异步切换、触点抖动或亚稳态安全。

## 怎样读日志

`tick=0` 是第一次 BUSY 上升。`rst_n` 低有效，`load/send/din` 是外部输入。`busy/env/ir` 是上升沿更新后的实测三位，`wb/we/wi` 是独立期望。每拍均检查，`TRACE` 只保留输入变化、包络或忙信号边沿、关键载波点和指定观察点。原版保留 172 行，故障版保留 188 行。记录中相邻的两行通常不相隔一拍。上游日志用 ns，探针使用独立相对拍号，结尾 Icarus 报告的仿真时间精度为 1 ps。

| 拍号 | 动作和判据 |
| --- | --- |
| −10、−8 | 先拉高 LOAD_ADDR，再锁存 A5。 |
| −2、0 | SEND 拉高，两拍后在空闲态锁存地址 A5 与命令 3C。 |
| 2,002 | 忙期可装载新地址 5A。第一帧继续使用 A5。 |
| 6,002 | 发送命令 81 的同步事件到达时仍忙，没有新帧。 |
| 136,125 | 第一帧停止脉冲结束。余下 71 个单位静默期间 BUSY 仍为 1。 |
| 215,998、216,000 | 发送命令 42 的引脚先变高。两拍后判断请求时，沿前仍在帧尾，沿后 BUSY 降低。这一请求不会排队。 |
| 216,010 | 新的同步事件得到接受。第二帧地址 5A、命令 69。 |
| 432,020、432,030 | 第三帧刚开始便遇到同步复位，三个输出在复位沿后立即清零。 |

## 离线审计与复跑

在平台根目录运行。离线审计只需 Python 3.8 或更高版本。仿真环境为 Windows 下的 WSL Ubuntu-20.04 x86-64 或相应 Linux 环境。需要 GNU Make、tar、curl、libreadline.so.8、libzstd.so.1 和允许执行的 `/tmp`。运行过程没有全局安装。

```powershell
python -B labs/nec/audit.py
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python -B labs/nec/setup.py
python -B labs/nec/run.py nec
python -B labs/nec/run.py nec --fault
python -B labs/nec/run.py nec --all
```

首次联网准备时，Linux 直接执行 `bash labs/newrtl/setup.sh`。共用安装器提供固定版 Icarus Verilog 12.0 和 `labs/newrtl/.cache/py311.tar.gz`。本项目的 [setup.py](setup.py) 只把 [七个固定 wheel](wheels.json) 下载到本项目的 `.cache`，逐个校验。已有缓存可跳过两个准备步骤。每次正常运行都在随机临时目录展开只读来源的独立 Python 3.11.13，再离线装入 [固定依赖](requirements.txt)，包括 [上游指定的](vendor/nec/test/requirements.txt) cocotb 2.1.0 与 pytest 8.4.2。没有修改原平台的 Python 环境。日志中 pygpi 自报 3.11.14 来自 [cocotb 分发包编译时的 PY_VERSION](https://github.com/cocotb/cocotb/blob/v2.1.0/src/cocotb/share/lib/pygpi/embed.cpp#L114)，运行解释器版本由脚本用 `sys.version` 实测。

正常入口含 CI 和独立检查。`--all` 还会重跑两种文档导出，故障入口只需 Icarus 和系统 Python。新证据落在 `.runs/`，与只读 `logs/` 分开。若日志校验失败，请先看具体的首条仿真错误。
