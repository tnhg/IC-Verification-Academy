# 同一个种子能复现同一笔吗

[进入对照课](http://127.0.0.1:38180/#/lesson/job-alu-probe) · [ALU 项目](http://127.0.0.1:38180/#/project/uvm-alu) · [填写缺陷单](http://127.0.0.1:38180/#/debug/uvm-alu)

本实验复用 [已验收的 ALU 工程](../uvm/README.md) 和[原检查器](../uvm/checks/alu.sv)，固定[上游提交](https://github.com/yzecharia/alu-uvm-testbench/tree/b64fdf16bda2dfb3ab7eff975551c45f1d624c5c)。沿用课堂工程已有的两处 `$fatal` 参数适配。上游代码和旧日志都留在原目录。

## 独立复现

在平台根目录执行。后两项需要本机 Vivado 2023.2 的 xvlog、xelab、xsim，运行其中之一即可重做六次编译和十二场仿真。测试台使用预编译的 UVM 1.2，种子固定为 1。若更换工具、版本或随机化实现，须重新核查序列。

```text
python -B -X utf8 labs/aluprobe/audit.py
python -B -X utf8 labs/aluprobe/test_evidence.py
python -B -X utf8 labs/aluprobe/run.py
python -B -X utf8 tests/alu_api.py --live
```

`run.py` 在临时目录复制已校验的 RTL、测试台与主检查器。每个配置先按正常逻辑编译，再把同一处加法换成减法重编译。每个快照分别运行 add_test 与 random_test。全部通过语义核查后，新运行记录保存在 `.runs/`。归档 [logs](logs) 与[摘要](evidence.json)不随复跑变化。仓库内不保存修改后的故障 RTL。

| 观测配置 | 正常组首笔 A、B | 注错组首差 | 注错结果与报错时间 |
| --- | --- | --- | --- |
| [原检查器 · 加法](logs/base.normal.add_test.log) | 206、198 | [第 1 笔](logs/base.fault.add_test.log) | 0194 → 0008，55 ns |
| [原位置加打印 · 加法](logs/inline.normal.add_test.log) | 206、198 | [第 1 笔](logs/inline.fault.add_test.log) | 0194 → 0008，55 ns |
| [附加观测模块 · 加法](logs/side.normal.add_test.log) | 109、107 | [第 1 笔](logs/side.fault.add_test.log) | 00D8 → 0002，55 ns |
| [原检查器 · 混合](logs/base.normal.random_test.log) | 125、124 | [第 2 笔](logs/base.fault.random_test.log) | 0174 → 0052，85 ns |
| [原位置加打印 · 混合](logs/inline.normal.random_test.log) | 125、124 | [第 2 笔](logs/inline.fault.random_test.log) | 0174 → 0052，85 ns |
| [附加观测模块 · 混合](logs/side.normal.random_test.log) | 247、109 | [第 1 笔](logs/side.fault.random_test.log) | 0164 → 008A，55 ns |

## 三处容易混淆的证据

1. 原检查器先核对结果，再执行 `n++`、打印 `ALU_TRACE` 并清除 busy。若首笔出错，add 已为 1，n 仍为 0，pending 仍为 1。原故障行只给出期望值和返回值。[加打印的版本](inline.sv)在接收输入后和比较前另记两行，能直接查到该次运行的操作数。
2. [附加模块](trace.sv)只读取引脚。它在下降沿观察已经稳定的返回，原检查器在下一个上升沿比较。以加法为例，45 ns 接收，50 ns 的 PIN_RES 和 55 ns 的 Fatal 对应同一笔。这次仿真加入独立模块后，首笔输入随构建配置改变。实验没有查明工具内部随机流的分配原因，也没有证明任何添加探针的操作都会改变输入。
3. 六场正常运行每场检查 10,000 笔。独立的 Python 验算按已打印的前五笔重算操作、结果和时刻，后面的数据按原记分板、操作总数、分类计数、待处理数和结束时刻复核。原检查器和加打印版本在这些证据上吻合。没有据此断言所有未打印的输入逐笔相同。

错误版预期在首个错加法处停止。即使工具退出码为零，也必须在相应时刻看到准确的 Fatal 和终止计数。正常组还必须看到原记分板的 Test PASS、分项总数与 UVM 报告汇总。XSim 预编译库保留一条关于 RANDC 位宽的已知诊断，详见构建原文。
