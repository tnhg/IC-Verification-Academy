# APB4 到 I²S 的数字接口验证

本模块取自 [Arvern-Silicon/arvern-ips 的 apb_i2s](https://github.com/Arvern-Silicon/arvern-ips/tree/6ec96869c094f97edbe229ecf536540741a1a7c3/apb_i2s)。仅使用数字字、寄存器和总线时序。设备工作在发送模式，课堂探针不接外部转换器，不加载任何媒体。

## 先跑三分钟课堂练习

在仓库根目录运行。前两条只用本地 Icarus Verilog 12.0，Windows 经 WSL 的 Ubuntu-20.04。工具准备沿用 `labs/newrtl/setup.sh`。后两条为离线验收，无需仿真器。

```sh
python labs/apbi2s/run.py apbi2s
python labs/apbi2s/run.py apbi2s --fault
python labs/apbi2s/audit.py
python labs/apbi2s/test_evidence.py
```

正常运行重新编译固定种子 71 的 `tx_formats` 与 `tx_underrun` 两个原始测试。前者执行 8 × 4 种格式与极性组合，后者检查空队列启动、写 1 清除与新事件在同拍发生、补入一个完整字和再次清除。成绩只计这两个原始测试。随后单独编译 `probe.sv`，只观察 APB 和模块对外引脚，逐位核对三帧与收尾。每次都使用新建的临时目录。当前结果保存在 `.runs`，归档留在 `logs`。

课堂探针保持 PCLK 连续，每 10 ns 一次上升沿，tick 从 1 开始。上升沿在 5 ns、15 ns 依次到达，ACCESS 的第 1065 拍对应 10645 ns。APB 的 irq_pre 取自 ACCESS 完成沿的寄存器更新前，irq_post 在该沿后 1 ns 读取。一切时间和编号都限定在当前测试台内。采用复位默认格式，左、右各一个 32 位槽，只有 16 位样本，延迟一个位时钟。复位后 TX_LOW=1，IRQ_EN=0，外部中断仍低。

1. 查第 4、7、9 次访问的选通位。此模块的 TXDATA 只接受整字写。两笔有效写入依次为 A55A8001 和 7E811234，低 16 位左声道先发。
2. 第 11 次访问在 tick=40 启动，帧边界为 41、553、1065。一次采样占 8 个总线周期，每帧 64 次采样。首个采样相对帧边界晚 4 个总线周期。第三帧为零值，末尾再有一次收尾采样，总共 193 次。
3. 第 16 次访问令 IRQ_EN=4，只有欠载会触发外部中断。第 20 次访问恰逢第三帧，清除欠载与新欠载同时发生。正常版保留新事件，第 21 次读回 PEND=5。第 22 次再清除，随后只剩实时水位，PEND=1。

## 为什么故障退出 0 也可能是失败

`--fault` 只改临时副本 `apb_i2s.v` 第 585 行，将 `set | (old & ~clear)` 改成 `(set | old) & ~clear`。原件不变。两版 `tx_formats` 都通过。故障版 `tx_underrun` 的上游检查报错并打印 `SIMULATION FAILED`，使用 `$finish` 因此返回 0。归档中 `COVERAGE HIT: w1c_event_race` 也仍然存在，表示场景到达，不能据此判成功。

独立探针的首个差异位于第 20 次 APB 访问、tick=1065。中断预期 1，实测 0。第 21 次访问读到 1，预期 5。探针保留完整帧并汇报三个不符项后 `$fatal` 返回 1。脚本逐行比对两份原始输出、课堂探针输出和返回码，只有这套负例被正确检出时才输出 `DETECTED`。

## 原生测试台的时间标签

原始 `bench/verilog/timescale.v` 使用 1 ns / 100 ps。`apb_tasks.v` 第 211 行和 `tb_apb_i2s.v` 第 563 行在 `%t` 后直接拼接 ns。本次 Icarus 12.0 中，默认 `%t` 数值按 100 ps 计。该限制同时影响部分通过报告和注错报告。切勿将原始标签直接用作实际纳秒，也不要把未使用 `%t` 的整数参数统一除以十。

| 测试和条件 | 原始标签 | 实际时间 | 观察结果 |
|---|---|---|---|
| reset_values 首次 APB 读 | 10000 ns | 1000 ns | timing.log 第 86、157 行 |
| tx_underrun 临时注错 | 783760 ns | 78376 ns | timing.log 第 340、367 行 |

`timing.py` 保留原件、独立只读观察、仅改显示格式三个版本。`replay_time.py` 复用原有 `./run`、每次配置与种子，编译器另外带一个 `format.sv` 旁路顶层。它只设置 `$timeformat(-9,0,"",0)`，并在 APB 读取检查的实际下降沿采集 `$realtime`、`$time`、`%t`、地址、读回值。不会写 DUT 或生成新激励。

普通回归 51 份 605 行，全配置扫描 111 份 1409 行。共 162 份、2014 行。每一行的时间修正后与对应旁路记录一致。除观测行、原始时间数字及其对齐空格外，模拟器正文逐行相同。`time-map.tsv` 给出原始文件、原始行号、复测与独立时钟行号，均从 1 开始。原始日志永远单独保留。原生被测代码及判词均未改动。

```sh
python labs/apbi2s/timing.py
python labs/apbi2s/replay_time.py
```

## 独立复跑全量目标

```sh
python labs/apbi2s/extended.py regression
python labs/apbi2s/extended.py sweep
python labs/apbi2s/extended.py lint
python labs/apbi2s/extended.py coverage
```

| 入口 | 原生目标 | 口径 |
|---|---|---|
| regression | ./run_all | 6 组配置 × 25 个测试。138 通过，12 不适用，无失败、异常终止。 |
| sweep | ./run_all -sweep | 13 × 25。301 通过，24 不适用，无失败、编译失败、缺失或无结论。48 个强制功能桶全部命中。 |
| lint | ./run_lint 和 ./run_lint -sweep | 默认检查和 12 组参数检查均通过。 |
| coverage | ./run_all -cov | Verilator 的行、分支和翻转覆盖。按每一组测试重新构建 C++ 模型。 |

普通回归和扫描的种子由上游脚本产生，重跑会变化。扫描包含普通回归的配置，不相加宣称 475 种不同测试。关闭接收路径时包括环回在内的 7 项不适用，关闭发送路径时 5 项不适用。普通回归各一组，扫描各两组。`matrix.py` 逐份核对配置、种子、跳过理由、完成标记与覆盖桶。记录中临时目录已统一为 `<WORK>`。

Icarus 的私有 VVP 启动路径由 `setup_tools.py` 在临时工具配置中重定位，上游脚本和源文件逐个按 Git 对象与 SHA-256 核对。Verilator 5.052 和 GCC 10.5.0 复用 `labs/credit/runtime.py` 的本地缓存。覆盖入口限制 6 路构建，运行可能需要数十分钟。统计以本机原生仿真为限，不代表板级时钟约束、模拟电气质量或综合签核。

## 代码覆盖分母

本次 `./run_all -cov` 以 Verilator 5.052 执行 325 个配对。301 个通过、24 个不适用，无失败和编译失败。`cov_report.py cov/dats --lint` 退出 0，26 条豁免均匹配未命中的点。上游脚本 `cov_vlfix.py` 使用构建目录内的局部头文件处理宽向量翻转计数，不改系统安装。

| 排除 130 个源码位置、784 个实例覆盖点后 | 行 | 分支 | 翻转 |
|---|---:|---:|---:|
| 按源码位置合并 | 9 / 9 | 92 / 92 | 9481 / 9481 |
| 分别计入每个实例 | 139 / 159 | 794 / 800 | 35722 / 36601 |

前一行代表不同配置或实例可共同命中同一源码位置。后一行分别统计，结果仍有缺口，不能用合并值证明每个实例都测到了。源码位置计数由 Verilator 的插桩定义，不等于源码自然行数。豁免依据见 `vendor/apbi2s/apb_i2s/sim/rtl_sim/run/waivers_cov.md`。归档保留完整目标输出和逐项豁免审计，不分发构建目录、模型二进制或第三方媒体。

## 来源边界

`vendor/apbi2s` 保留原仓库根 BSD-3-Clause 许可证、APB I²S 数字验证所需的 RTL、测试、脚本、规格和共享 `arv_primitives/rtl/verilog`。11 份 RTL 均标明 BSD-3-Clause。`source.json` 标明固定提交、Git 树和 70 份文件的原始对象编号与 SHA-256。未收录其他 IP、文档动图、软件驱动或需商业工具的综合流程。探针、格式化观察器与 Python 核验脚本是课堂附加材料。
