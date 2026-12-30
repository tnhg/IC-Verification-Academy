# SPI 的发送参数、采样位和打印文字

[改一位实测](http://127.0.0.1:38180/#/lesson/spi-echo)使用 [Nandland SPI 主机](https://github.com/nandland/spi-master/tree/1ab581969f8ea2f794072a144b55cd74e5a54f34) 的原版 Verilog RTL，保留 [MIT 许可](../../../labs/sv/spi/LICENSE)。主机输出 MOSI 直接接回 MISO，未接真实外设。这里选用不含片选控制的基础模块，未检查板级时序。

## 从 C1 改成 41

1. 从 [第 1 件作品第 4 步](http://127.0.0.1:38180/#/core/1/4)进入 SPI 主机，点“改一位，预测收到的字节”。保留默认模式 3。将第 7 位从 1 改为 0，先填接收预测。
2. 选一处采样。模式 3 空闲为高，按第一列的第二次跳变采第一位。把这一帧的八个采样值按先后分成左右各四位。对照 [all.log 的第 309 行](logs/all.log#L309)。
3. 另查下面的打印练习。原测试台 [第 75、76 行](../../../labs/sv/spi/Verilog/sim/SPI_Master_TB.sv#L75-L76) 中只有接收数据由变量打印。发送文字为固定的 C1。第二次只改临时测试台第 75 行，保留打印和 RTL。答案要能解释 [原记录](logs/original.log#L38) 与 [新记录](logs/label.log#L38) 的不同。

| 观测项 | 独立探针第 309 行 | 原测试台 | 改动后的测试台 |
| --- | --- | --- | --- |
| 输入接受时刻 | 43,635 ns | 86 ns | 86 ns |
| 第一次与末次采样 | 43,725、44,285 ns | 122、346 ns | 122、346 ns |
| MOSI 高位先发 | 0100 0001 | 1100 0001 | 0100 0001 |
| 回环收到 | 41 | C1 | 41 |
| 打印的发送标签 | 通过变量读取 | C1 | C1 |

## 复现

```powershell
python -B research/round29/spi-byte/run.py --audit
python -B research/round29/spi-byte/byte_audit.py
python -B research/round29/spi-byte/run.py
```

前两条不调用仿真器。第三条需要 XSim 2023.2 的 xvlog、xelab、xsim 在 PATH 中。脚本核对源文件摘要，以 1 ns / 1 ps 展开并在临时目录运行三次，复核记录后把新输出留在 `.runs`。平台资料和复跑数据各自保存。

[独立探针](probe.sv)让四种模式各发送全部 256 个字节，主时钟周期 10 ns、SCLK 半周期 40 ns。每帧恰好接受一次，时钟依次跳变 16 次。逐位比较 MOSI，核对 8 次采样、一次接收脉冲及其宽度。脉冲上升后 1 ns 核对收到的字节。日志里 pins 是 16 个跳变时刻的读数，bits 只取 8 个采样沿。在本版本中，模式 0、2 的最后一个非采样沿会再次输出最高位，不能把它多算一次。

[原测试台波形](logs/original.vcd)与[只改首个参数的波形](logs/label.vcd)使用实测的 4 ns 主时钟周期。两条记录各有 3 个输入和 3 个回复。离线解析器从顶层引脚重建握手，在模式 3 的每个采样沿之前 1 ps 读取 MOSI，检查沿上没有变动，再核对 RX_DV 和 RX 数据。结果见[引脚摘录](logs/ports.log)。课堂练习不计入原项目的 5 项入口，通过预测也不会得到一次本机重跑记录。
