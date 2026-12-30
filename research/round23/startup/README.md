# 用同一份启动探针复核第一格

[互动课](http://127.0.0.1:38180/#/lesson/job-first-pixel)使用 [startup.v](../../../labs/vga/startup.v) 和 [固定提交](https://github.com/zaaynn123/VGA_FPGA/tree/cdb6c2caa74cc42a7987e1331f463236440bc44c) 的三个 RTL 原件。测试从启动后第一个下降沿观察，开关保持为 0，第一条色带应为白色。记录均来自本机。

| 仿真器与参数 | 10 ns 色带号 | 80 ns 引脚 | 120 ns 引脚 | 证据 |
| --- | --- | --- | --- | --- |
| Icarus 12.0 `-g2005` | 0 | FF | FF | [上游指定模式](../../../labs/vga/logs/language.log#L8) |
| Icarus 12.0 `-g2012` | x | XX | FF | [负向对照](../../../labs/vga/logs/language.log#L18) |
| XSim 2023.2 按 .v 编译 | 0 | FF | FF | [xvlog](xsim-v.log) |
| XSim 2023.2 按 -sv 编译 | 0 | FF | FF | [xvlog -sv](xsim-sv.log) |

Icarus 的第二组在 80 ns 存下首格引脚值，120 ns 核对第二格后才报告首格失败。10 ns 时四组的像素坐标 x 都是 0。色带号 col 由 test_pattern.v 中的 column 组合逻辑计算。80 ns 读到的内部坐标为 1，RGB 输出寄存器仍对应第 0 列。现象与初始化时组合逻辑的首次求值时机有关，尚未从仿真器内部确认原因。未测实体硬件。XSim 只用于短探针对照，原工程的全帧验收使用 Icarus 的指定语言模式。

在平台根目录执行 `python -B research/round23/startup/run.py --audit` 核验两份 XSim 归档，省略 `--audit` 可重新仿真，结果在本目录下的 `.build`。原始 Icarus 对照用 `python -B labs/vga/run.py vga --compare` 复跑。
