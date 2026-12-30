# SPI 从机的两次原版构建

核验对象为 [XhovaniM8/spi-register-slave](https://github.com/XhovaniM8/spi-register-slave/tree/3f3cad908f17d679aca7bd360ec0430fa99fe560) 提交 `3f3cad908f17d679aca7bd360ec0430fa99fe560`。原版说明把构建与上板列为未验证项。本机分别在两个新目录中运行 [原 Tcl](../../../labs/spislave/vendor/spislave/fpga/arty_s7/build.tcl)，未改 RTL、约束或工具策略。目标是 `xc7s25csga324-1`，工具为 Vivado 2023.2。未连接硬件。

## 复核方法

将 [vendor/spislave](../../../labs/spislave/vendor/spislave) 复制到可写的空目录。在配置好 Vivado 的 64 位 Windows 终端中，进入副本根目录运行 `vivado -mode batch -source fpga/arty_s7/build.tcl`。原脚本在副本的 build/arty_s7 写入报告并覆盖同名输出。第二次使用独立的 TMP 和 TEMP。启动终端若缺 PROCESSOR_ARCHITECTURE，Vivado 的批处理可能在写日志前就退出。本机仅在构建进程中补上 AMD64。

在平台根目录运行 `python -B research/round27/spi-impl/audit.py` 可离线核对[输入版本与归档摘要](results.json)、五个工具阶段、两份时序报告和生成记录。两份 .bit 均为 1,241,912 字节，首次出现 AA995566 的零起点偏移均为 156。本机逐字节比较，从该位置到末尾的内容相同。归档只包含长度和摘要，复核脚本不会读取未分发的 .bit。

| 运行 | 控制台 | Vivado 日志 | 布线后时序 | 资源 |
| --- | --- | --- | --- | --- |
| 第一次 | [输出](1-console.log) | [日志](1-tool.log) | [报告](1-timing.rpt) | [报告](1-utilization.rpt) |
| 更新临时目录后 | [输出](2-console.log) | [日志](2-tool.log) | [报告](2-timing.rpt) | [报告](2-utilization.rpt) |

两次均返回 0，综合、优化、布局、布线、生成比特流阶段均完成。日志与报告保留原始行序，将计算机名、工作副本路径及用户目录用占位符代替，换行统一为 LF。

## 读报告先看约束

[时钟与引脚](../../../labs/spislave/vendor/spislave/fpga/arty_s7/arty_s7.xdc)设定 83.333 ns 的系统时钟周期。两份时序摘要第 141 行的 WNS 为 +79.413 ns，WHS 为 +0.143 ns。建立、保持端点各为 205 个，均无失败。这里和数字仿真的 10 ns 系统时钟属于不同运行条件。

XDC 用 `set_false_path` 排除来自复位、开关、SPI 输入以及通往 LED、MISO 的外部路径。因此内部约束满足不能证明板级接口建立保持时间、亚稳态安全、传输频率上限或实物通信。接口扫描范围见[实验说明](../../../labs/spislave/README.md)。

两次均有一次 `Synth 8-7080` 提示未满足并行综合条件。两次控制台各有两行 Windows 提示 “The system cannot find the path specified.”，发生在综合期间，Vivado 日志中未出现相同文本。独立临时目录复跑依然可见，原因未确定。没有严重警告或工具错误。布线、时序和比特流输出均已检查。
