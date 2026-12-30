# AXI4-Lite 外设和一笔不能丢的中断

代码来自 Nexatiron 的 [AXI4-Lite-Peripheral-Testbench 固定提交](https://github.com/Nexatiron/AXI4-Lite-Peripheral-Testbench/tree/aa13c1b716692e1709f5e1244eec5aa8639d5d86)。完整九个文件原样保存在 [vendor/axigpio](vendor/axigpio)，包括 [MIT 授权](vendor/axigpio/LICENSE)、原始脚本和测试台。[源码清单](source.json) 保存 [固定版本 ZIP](https://codeload.github.com/Nexatiron/AXI4-Lite-Peripheral-Testbench/zip/aa13c1b716692e1709f5e1244eec5aa8639d5d86) 与单文件的 SHA-256。正常实验不修改原始代码。注错仅改临时目录内一行逻辑。

## 先看这条需求

定时器每次到期，硬件就把状态寄存器 `0x044` 的第 0 位置 1。处理器看完后，向这一位写 1 表示请求清零，这种行为称为 W1C。如果两件事落在同一拍，本外设要求保留新事件。这条优先级来自[该外设的寄存器表](vendor/axigpio/README.md)，不能从总线握手规则推导出来。

只看第 0 位时，正确实现可以写成 `新状态 = (旧状态 & ~清除请求) | 到期事件`。当前状态为 0，清除和到期同时为 1 时，结果必须为 1。如果先置位再清除，结果变成 0。处理器仍可能得到成功的总线响应，因而还需要独立检查状态位与中断引脚。

## 复跑

运行器将本轮编译所需的文件复制到 WSL 的 /tmp，在 Linux 文件系统里执行 Make。这样可以避免 Windows 挂载盘上的时间戳差异触发时钟偏差警告。构建和诊断检查通过后，运行器才把结果发布到 .runs。若仍有时钟警告，本轮会判失败。

从平台项目根目录打开 PowerShell。默认两条仿真命令复用 WSL Ubuntu-20.04 的 GNU Make、Python 3 和 `labs/newrtl/.runtime/icarus` 中的 Icarus 12.0，离线运行。入口给编译器和模拟器指定已有库的位置，未改上游 Makefile。单条外部命令设有超时。

```powershell
python labs/axigpio/run.py axigpio
python labs/axigpio/run.py axigpio --fault
python labs/axigpio/audit.py
```

[正常日志](logs/axigpio.log) 和 [注错日志](logs/axigpio.fault.log) 是归档记录。[运行脚本](run.py) 把复跑记录写入本项目的 `.runs/`。离线审计校验 [证据清单](evidence.json)、源码、测试数量、精确的失败位置、逐拍字段和进程返回码。只有上游第 7 组恰好报出预期的 1 个失败，协议检查零错误，且独立探针也以预期原因停止，负例才会报告 `DETECTED`。负例内部的 make 和 vvp 分别退出 2、1，外层确认两次检测符合预期后退出 0。

## 一次复跑是怎样计数的

| 范围 | 通过项目 | 检查重点 |
|---|---:|---|
| 原 `make sim` | 9 组场景 | 默认 8 位地址、16 位 GPIO。复位、读写错开与背压、非法地址、字节掩码、GPIO、定时器、清除优先级、随机读写、中途复位 |
| `lanes` | 1 | 12 位地址、32 位 GPIO。3 种地址和数据到达顺序乘 16 种 WSTRB。先握手的通道立即改变输入，验证外设确实锁存。还在写响应暂停期间读取并保持两种响应 |
| `recover` | 1 | 复位分别打断仅有地址和仅有数据的事务，再写完整数据。访问 0x104 和 0x005 时检查 4 次读写错误响应，以及 0x004 和方向寄存器的原值 |
| `collision` | 1 | 单次倒计时到期与软件清除同拍，检查中断引脚、状态读回和稍后一次正常清除 |

上游一共 856 项检查，包含 200 轮固定初始种子 `0xC0FFEE42` 的随机写读。这里按 9 组上游场景加 3 项独立测试计为 **12 项**。掩码组合、随机轮次、静态检查、重复仿真和注错均不重复计数。

## 从日志还原一笔中断

[独立检查器](probes.sv) 在下降沿驱动，上升沿核对每个预定握手，等 1 ns 让非阻塞赋值更新后采样。输入先写入重载值 2、比较值 15，并仅允许到期中断。一次性模式防止下一次周期事件把丢失的状态重新置 1。

| tick | 这一拍完成的握手 | 边沿后的计数 | 正常 irq | 观察点 |
|---:|---|---:|---:|---|
| 0 | AW、W | 2 | 0 | 控制寄存器 0x030 写 0x29，装载计数并启动 |
| 1 | B | 1 | 0 | 确认写响应 |
| 2 | AW | 0 | 0 | 先锁存状态寄存器地址 0x044 |
| 3 | W | 0 | 1 | 旧计数为 0，本拍到期。写数据为 1，低字节有效 |
| 4 | B、AR | 0 | 1 | 写响应与读请求同时握手，边沿后 rv 为 1，rd 为 1 |
| 5 | R | 0 | 1 | 接收读数据。边沿后 rv 回到 0 |
| 6 | AW、W | 0 | 0 | 再次写 1，当前没有新事件，可以清除 |
| 7 | B、AR | 0 | 0 | 边沿后 rv 为 1，rd 为 0 |
| 8 | R | 0 | 0 | 收到清除后的状态 |

`aw/w/b/ar/r` 表示这个上升沿发生的传输。`addr` 仅在 AW 或 AR 握手时有效，`data/strb` 仅在 W 握手时有效。tick=3 的地址栏即使显示 000，本次写入仍使用上一拍锁存的 044。`rv/rd` 是边沿后读通道的有效位和数据，rv 为 0 时不解释 rd。计数值来自内部观测，只用于讲解。探针在 HDL 中依据引脚和响应判分，归档审计还核对了计数轨迹。注错时 tick=3 的 irq 为 0，tick=4 的 rd 也为 0。

## 可选复跑原仓库的其他目标

[完整构建记录](logs/axigpio.all.log) 另行保存。以下命令可复现原目标，第一次下载约 10 MB 的固定软件包。只在 `.runs/packages/` 缓存包文件，执行前校验摘要并在一次性目录中解包，不安装系统软件。该步骤适用于 x86-64 Linux / WSL Ubuntu-20.04，需已有 `dpkg-deb`。

```powershell
python labs/axigpio/extras.py
python labs/axigpio/run.py axigpio --all
```

[extras.py](extras.py) 固定 PyPI 的 Verilator 5.054 可执行文件及标准定义、Ubuntu focal 的 Yosys 0.9 和 libtcl8.6。旧版 Verilator 4.038 不认识源码中的 UNUSEDSIGNAL 指令。选用新版工具保留原文件和原检查条件。`--all` 单独运行上游 `make all`、`make wave` 和 `make clean`。在三组地址与 GPIO 位宽 (8,16)、(12,32)、(8,8) 下运行 lint。Yosys 执行原脚本的 `hierarchy -check`、`proc`、`opt`、`check -assert` 与统计，报告零项结构问题。波形检查顶层名和结束时间 23,865,000 ps，复跑后可在 `.runs/axigpio.vcd` 查看。

## 结论边界

上游协议检查器覆盖响应合法性、部分信号的 X/Z、背压稳定性等规则。独立驱动器对本外设规定的握手时刻做断言，不适合直接当作任意 AXI 从设备的时序规范。访问权限位 AWPROT、ARPROT 在本设计中未实施权限控制。扩展仿真只覆盖列出的参数和场景。结构检查没有进行目标器件映射、时序收敛、板级或亚稳态验证。
