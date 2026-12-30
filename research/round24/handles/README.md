# 两份相同的类参数源码，四份仿真记录

先做[传参实验](http://127.0.0.1:38180/#/lesson/sv-handle-pass)，再对照[广播实验](../../../labs/broadcast/README.md)。两个实验分别回答谁能重新赋值和谁能改动共享字段。

## 把任务返回前后分开

| 同一份源码 | 观测点 | XSim 2023.2 | Verilator 5.052 |
| --- | --- | --- | --- |
| [input 与 ref](../../../labs/exercises/src/handle-input.sv) | 两个任务内依次查看 a、b 的 data | [9、9](../../../labs/exercises/logs/handle-input.log) | [9、17](handle-input.log) |
| 同上 | 两次调用均已返回 | 9、17 | 9、17 |
| [inout 与 ref](../../../labs/exercises/src/handle-inout.sv) | 1 ns，第二条线程读取 a、b 的 data | [8、8](../../../labs/exercises/logs/handle-inout.log) | [8、12](handle-inout.log) |
| 同上 | 2 ns，两条线程均已返回 | 12、12 | 12、12 |

`input` 传入的是句柄的值。`inout` 拷入后还要在返回时拷回。`ref` 与实参变量关联，所以给这个形参重新赋值应直接改变原变量。语义可对照 [IEEE 1800-2023](https://ieeexplore.ieee.org/document/10458102) 第 13.5 节。关于对象句柄的说明也见 [Accellera 早期草案第 10.4.2 节](https://www.eda-twiki.org/sv/SystemVerilog_3.1a_draft6_clean.pdf#page=123)。

两份源码都把旧对象保留到末尾。第一个实验中 `local` 是形参指向的对象值，`caller` 是调用方变量指向的对象值，`old` 是事先保留的旧对象值。第二个实验把任务内的修改放在 0 ns，另一个线程在 1 ns 采样，避开同时读写。两个例子都在任务返回前看到了工具差异。只读 `RESULT` 行会错过这件事。这里只报告对应版本和编译选项的实测，未定位模拟器内部原因。

## 复核

平台根目录运行。第一行只核对归档。后四行刷新独立的运行目录，再对照两次实际执行，归档不变。

```text
python -B research/round24/handles/audit.py
python -B labs/exercises/run.py handle-input
python -B labs/exercises/run.py handle-inout
python -B research/round24/handles/probe.py
python -B research/round24/handles/audit.py --rerun
```

XSim 需 Vivado 2023.2 的命令行工具在 PATH。Verilator 使用 [credit 运行环境](../../../labs/credit/README.md)的固定私有缓存。Windows 调用 WSL Ubuntu-20.04，首次准备按该文档执行。两台工具均给定 1 ns / 1 ps。页面和离线审计从 [evidence.json](evidence.json) 读取相同的六项摘要。其他工具版本的差异要另行记录，不要替换原证据来消除告警。
