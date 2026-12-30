# 跟着采样沿调试 SVA

先在纸上画三列，分别写下触发拍、检查拍和实际结果。打开 [第一题](src/same-cycle.sv) 和 [第二题](src/next-cycle.sv)，把 `fault` 看作 1。两题使用同一段故障波形。先预测各自第一次违例的拍号，再去看日志。

这四题用独立的小型测试平台讲解并发断言。每题只有一条待查规则，没有完整的总线或处理器。不能用这里的通过结果推断整条接口已经验证完毕。

## 从信号读到断言

时钟周期为 10 ns。第 1 个上升沿在 5 ns，第 n 个上升沿在 `10 × n − 5` ns。测试平台在首次采样前给出输入，之后在下降沿切换输入，所有观察信号在上升沿附近保持稳定。

1. 找到 `@(posedge clk)`。每个上升沿都提供一个采样点。
2. 看蕴含符号左侧的条件，称为前件。前件成立就记下这次触发。前件不成立时，蕴含可空成功，不能据此断言应答逻辑已经受过检查。
3. 找右侧后件的起始拍。`|->` 从前件结束的那一拍开始，`|=>` 从下一拍开始。本组题的前件和后件各自只占一个采样点。
4. 对正在等待的检查留一行记录。某一拍可以既完成上一次检查，又启动新检查，也可能因为复位而撤销待查项。

## 上机复现

已在 Windows、Python 3.10 与 Vivado 2023.2 XSim 运行。用带有 `xvlog`、`xelab`、`xsim` 的命令行，在平台根目录执行。没有仿真器时，可以运行最后一行检查已保存的日志。

```powershell
python labs/assertions/run.py same-cycle --fault
python labs/assertions/run.py same-cycle
python labs/assertions/run.py all --fault
python labs/assertions/run.py all
python labs/assertions/audit.py
```

加 `--fault` 会把 `FAULT` 作为仿真参数传入，每个实验仅改变某一拍的一个信号。若捕获且仅捕获预期的那一次违例，程序输出 `DETECTED`。去掉参数后使用修复波形，全部检查符合预期才输出 `PASS`。任一工具失败、警告、提前结束或采样有差异都会使本次复跑失败。

## 核对答案

| 实验 | 真正触发的拍 | 完成检查的拍 | 首次违例 | 正常记录 | 注错记录 |
| --- | --- | --- | --- | --- | --- |
| [same-cycle](src/same-cycle.sv) | 2、4、6 | 2、4、6 | 第 4 拍，35 ns | [正常](logs/same-cycle.log) | [注错](logs/same-cycle.fault.log) |
| [next-cycle](src/next-cycle.sv) | 2、4、6 | 3、5、7 | 第 7 拍，65 ns | [正常](logs/next-cycle.log) | [注错](logs/next-cycle.fault.log) |
| [backpressure](src/backpressure.sv) | 2、3、6 | 3、4、7 | 第 4 拍，35 ns | [正常](logs/backpressure.log) | [注错](logs/backpressure.fault.log) |
| [reset-guard](src/reset-guard.sv) | 2、5、7 | 6、8 | 第 8 拍，75 ns | [正常](logs/reset-guard.log) | [注错](logs/reset-guard.fault.log) |

**为什么 ready 已经是 1，仍会报错？** 第 3 拍的 `valid && !ready` 启动了一次保持检查。第 4 拍决定是否能接收，接收的数据仍应等于第 3 拍等待的数据。故障波形把 42 换成了 43。第 5 拍可以交接新数据。

**为什么复位题触发三次，却只检查两次？** 第 2 拍在 15 ns 启动一次检查。20 ns 的下降沿把 `rst_n` 置 0，`disable iff (!rst_n)` 异步撤销了这次检查。复位期间第 4 拍的请求也不会启动新检查。第 5、7 拍的请求都应检查。

## 读一条仿真记录

背压实验的故障日志包含以下片段。原始记录里的路径在此省略。

```text
SAMPLE cycle=3 ns=25 valid=1 ready=0 data=42
...
SAMPLE cycle=4 ns=35 valid=1 ready=1 data=43
Time: 35 ns Started: 25 ns Scope: /experiment ...
VIOLATION ap_hold cycle=4 ns=35
```

`Started` 由 XSim 给出，标识该次断言尝试的起点。`Time` 对应该次检查产生结果的时刻。`HIT` 和 `VIOLATION` 由断言的成功、失败动作打印。实验故意让仿真在捕获违例后继续运行，以便发现额外误报。只看进程返回值会漏掉这种违例。

[复跑程序](run.py) 把每次仿真放在独立临时目录，保留最新完整记录到 `.build/`。程序用另一套按拍计算的 Python 规则对照 [采样表](cases.json)，检查每一行波形、每次动作、触发和结束时间、断言所在行、结束时刻、工具返回值及源码摘要。时钟与复位模型只适用于这里的固定输入，不能直接用来分析其他 SVA。检查日志格式以 XSim 2023.2 为准。

[离线审计](audit.py) 还会在内存中删去采样、改动断言标签或时刻等，确认这些异常都会被查出。平台展示 `logs/` 的存档。维护者修改实验后，可在完整核对预期后追加 `--record` 更新对应模式的存档，最后对两种模式一起执行离线审计。
