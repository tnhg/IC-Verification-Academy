# SPI 从机 · 少一位能不能写入

本课拿从机的帧边界做实验。先只看片选、串行时钟和两条数据线，像主机那样重建字节。再多看两根内部信号，找到数据被提前写入的确切时刻。

[固定提交](https://github.com/XhovaniM8/spi-register-slave/tree/3f3cad908f17d679aca7bd360ec0430fa99fe560) · [MIT 原文](vendor/spislave/LICENSE) · [协议说明](vendor/spislave/README.md) · [源码清单](source.json)

`vendor/spislave/` 完整保留 XhovaniM8/spi-register-slave 的 10 份原始文件及 Copyright (c) 2026 Xhovani Mali。未改源码、Makefile、约束或测试台。原版许可要求再分发时保留版权和许可声明。该提交没有托管 CI 配置，复跑按 README 与 Makefile 的目标进行。

## 从哪里开始

| 看到的现象 | 打开源码 |
|---|---|
| 撤选后 MISO 为 Z | [顶层](vendor/spislave/rtl/baby_spi_top.v)的 `spi_cs_n ? 1'bz : miso`。引脚马上释放，内部选择信号仍要经过同步。 |
| 第 8 位收齐地址 | [从机](vendor/spislave/rtl/spi_slave.v)的 `HEADER_END` 判断和 `sclk_fall`。首个读数据位在报头之后送出。 |
| 第 16 位收齐数据 | 比较第 88 行用的沿前计数。写脉冲持续一拍，[寄存器组](vendor/spislave/rtl/spi_regs.v)在随后的系统时钟沿才改变。 |
| 片选不撤又多给时钟 | 计数停在 `FRAME_END`，本帧只能写一次。读完后 MISO 为 0，撤选后才为 Z。 |

## 离线审核和复跑

所有命令在平台根目录执行。离线审核只需 Python 3.8 以上和随包文件。

```text
python -B labs/spislave/audit.py
```

实测 Windows + WSL Ubuntu-20.04 x86_64。Windows runner 进入此名的发行版。Ubuntu 原生可用 python3 替代 python。复用 Icarus 12.0 和 Verilator 5.052 的平台缓存，已有缓存可直接跳过准备步骤。Windows 下先在 WSL 的仓库根目录执行 `bash labs/newrtl/setup.sh`，随后可回到 PowerShell。缺少 Verilator 时按 [credit 环境说明](../credit/README.md) 依次准备以下三项，最后一步会在私有目录编译，需完整开发工具。此处仅调用其静态检查器。

```text
python labs/nmea/runtime.py
python labs/apbscore/runtime.py
python -B labs/credit/runtime.py
```

| 命令 | 验收 |
|---|---|
| `python labs/spislave/run.py spislave` | 原版 `make sim`、`make lint`、`make clean`，随后是平台独立传输扫描与逐拍检查。 |
| `python labs/spislave/run.py spislave --fault` | 只变更临时副本中一次帧结束比较。仿真器应以 1 退出，仅当故障轨迹和预期完全一致时外层 runner 才以 0 退出。 |
| `python labs/spislave/viewer.py` | 仅波形目标需要。用 curl 在 `.cache` 准备 [固定摘要的 10 个包](gtk.json)，核验每一项。 |
| `python labs/spislave/run.py spislave --wave` | 执行上游 `make wave`，确认真实 GTKWave 3.3.103 窗口载入这次 VCD 后，在隔离的虚拟显示中关闭它。 |

波形复跑另需宿主的 `dpkg-deb`、`glib-compile-schemas`、`xvfb-run` 与 `xauth` 及基础运行库，Ubuntu 20.04 amd64 下验证。GTK、Tcl 等额外包仅解压到临时目录，不注册系统包。只打开本次测试台生成的本地波形。重新仿真的文件在 `.runs/`，与 `logs/` 原始归档分离。VCD 位于 `.runs/tb_baby_spi_top.vcd`，原文件的日期会随每次运行变化，故归档保留当时的摘要、字节数与时间范围。每次均独立核对输出与命令退出状态。

## 各项通过代表什么

1. [上游测试台](vendor/spislave/tb/tb_baby_spi_top.v)在一个入口中以 40、43、47、160 ns 四档半周期调用 run_tests，共输出 144 项计数检查。撤选高阻另有直接失败判断。波形目标完整重复这份测试并导出 0 至 650,220,000 ps 的 VCD。平台计 1 个原生测试，附加检查和波形重复运行均不叠加。`make lint` 按上游 `-Wall` 设置通过。原版顶层只在复位移位寄存器声明初始化处局部关闭 PROCASSINIT。
2. [独立主机与记分板](sweep.sv)检查全部 128 地址，每次试写后读目标和 5 个可写地址。再对 5 个可写地址分别覆盖全部 256 个字节，控制寄存器只保留低 2 位。四档半周期 × 10 档偏移 × 0–31 个上升沿，各执行写、同长度读、完整读回。另测撤选时翻转 SCLK、开关同步和复位后读回。共 7,303 次选中窗口，1,280 次截短、4,823 次恰好 16 位、1,200 次超长。核对 115,568 个位采样和 2,048 个寄存器总线写脉冲。只读与空地址也可收到脉冲，真正的数据更新由寄存器组决定。
3. [逐拍测试台](timeline.sv)与 [外部参考](model.py)独立描述 5 个窗口。上升沿后 1 ns 采样，tick 0 在 6 ns，之后每拍 10 ns。记录 845 拍，不使用 DUT 计数器生成期望值。`em/ew/eq` 分别对应健康参考的 MISO、写脉冲和 SCRATCH0。`we=0` 时日志主动把 `addr/wd` 遮为 00，不能据此推断内部总线复位值。原版和故障版使用同一份 expected.mem。审计额外重建两份日志的所有输入和实际输出，防止随意失败被当成负控成功。

## 带着一个问题看回放

第 2 帧本想向地址 04 写入 A5，却只送到第 15 位。头字节 04 的最低位为 0，数据只送出 `1010010`。若过早取最近八位，就会把地址末位和七位数据拼成 `01010010`，也就是 52。

| tick | 实际现象 |
|---|---|
| 268 | 外部第 15 次 SCLK 上升，两个版本的写脉冲都为 0。 |
| 270 → 271 | 临时副本把 `FRAME_END - 1'b1` 改成 `FRAME_END - 2'd2`。先多出写脉冲，再将 SCRATCH0 从 00 改成 52。 |
| 276 | 片选释放，MISO 均回到 Z。 |
| 362 → 364 | 下一帧读取地址 04。先出现 MISO 差异，再被外部主机于上升沿采到。完整读回分别为 00 和 52。 |
| 556 → 558 → 559 | 第 4 帧发满 16 位，原版看到最终位后产生写脉冲，接着存入 69。后面 8 个多余时钟不会再触发写入。故障版此前已写成 34。 |

检查器继续记录到第 844 拍，最后才集中报错。575 个不符采样点来自同一处教学变更，其中包括后续持续错误的寄存器状态。

## 结论边界

验证限定在原版顶层的 Mode 0、MSB 先发、7 位地址和 8 位数据。系统时钟周期 10 ns，至少是串行时钟频率的 8 倍，片选在首个上升沿前和末个下降沿后各保持至少半个串行周期。扫描相位相对系统时钟下降沿偏移 0.5 至 9.5 ns，避开同时间戳竞争，并保证选帧间有足够空闲。没有覆盖窄于系统采样间隔的撤选脉冲、时钟违约、所有参数组合、亚稳态、板上电气与多驱动争用。数字高阻只确认本从机释放引脚。

另见 [Vivado 2023.2 原版批处理构建证据](../../research/round27/spi-impl/)。独立构建退出 0，内部 WNS +79.413 ns，WHS +0.143 ns，生成 1,241,912 字节比特流。原 XDC 将外部引脚设为 false_path。综合器有 Synth 8-7080 并行条件提示，控制台另有两条未写入 vivado.log 的 Windows 路径信息。该构建不计仿真用例，也不代表已上板验证。
