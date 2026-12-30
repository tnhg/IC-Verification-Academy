# UVM 报告实验

三道预测题围绕同一个问题。日志里没有出现某条消息，怎样判断是数据正确、信息被过滤、报告被捕获，还是验证根本没有执行？

这些是独立的课堂微实验，专门验证报告机制，不模拟硬件，也不增加开源项目数。比较和报告都在仿真时刻 0 完成。每题先查看正常日志，写下预期变化，再去故障日志中找能推翻错误判断的证据。

## 运行方法

在仓库根目录使用 Python 3.10 或更高版本，不依赖第三方 Python 包。重新仿真需要在 PATH 中找到 Vivado 的 xvlog、xelab、xsim。已归档的结果来自 XSim 2023.2 自带的 UVM 1.2。

```text
python labs/reporting/run.py report-filter
python labs/reporting/run.py report-action
python labs/reporting/run.py report-catcher
python labs/reporting/run.py all
python labs/reporting/audit.py
```

每题在独立临时目录里编译一次，再用同一个快照启动两个仿真进程。第二次运行加 FAULT 注入一个已知问题。两次日志都符合判据后脚本才打印 PASS，末尾的 negative_control=detected 表示负例确实触发了指定错误。报告中的 UVM_ERROR 必须在正常场景为 0、负例为 1。负例还必须匹配准确的 ID、消息正文和出现时机。

最新复跑日志放在 .build/ 下，只有加 --record 才更新通过核验的存档。audit.py 可离线检查存档，末尾可追加一个题目 ID。它会核验源文件摘要、参数、测试名称、正常结束、逐步采样、终端明细、ID 与严重级别统计、退出计数和捕获器摘要。当前版本的预编译 UVM 库会触发 XSIM 43-4468，提示过宽的 randc 将按 rand 处理。本实验不使用随机化。脚本仅允许该已知库警告，并要求所有场景的 UVM_WARNING、UVM_FATAL 都为 0。

## 1. 信息消失以后，比较还做了吗

打开 [report-filter.sv](src/report-filter.sv)、[正常日志](logs/report-filter.log)和[故障日志](logs/report-filter-fault.log)。先按 SAMPLE 逐笔读，不要把末尾的 ID 汇总也算成逐笔消息。数据以十六进制显示。

| 步骤 | 对 DETAIL 的设置 | 正常时的比较结果 | 服务器累计 DETAIL |
| --- | --- | --- | ---: |
| 1 | 阈值 MEDIUM，信息要求 HIGH | 11 匹配 11 | 0 |
| 2 | 将 DETAIL 阈值提高到 HIGH | 22 匹配 22 | 1 |
| 3 | 将 DETAIL 动作改为 NO_ACTION | 33 匹配 33 | 1 |

正常运行确实检查了 3 笔，但只能看到第 2 笔的 UVM_INFO 明细。第三笔负例把实际值改成 32。因为这个 ID 的动作已经关闭，DETAIL 的错误也不会显示。比较函数独立累加 mismatched，最后由另一个 ID 的 FILTER_GUARD 报错。这是故意展示的危险配置。实际工程应限制过滤的严重级别和 ID，并保留独立的检查计数。

延伸练习可对照 [桥接器记分板](../uvm/bridge/tb/env/axi_to_apb_scoreboard.sv)的 SCB_MATCH 调用，找出在报告宏外执行的计数语句。

## 2. 只显示一条，为什么计了三条

打开 [report-action.sv](src/report-action.sv)、[正常日志](logs/report-action.log)和[故障日志](logs/report-action-fault.log)。信息级增量 info_delta 是三步实验开始后新增的 UVM_INFO 数量，排除了启动阶段已有的信息。quit 是 UVM 用来判断是否达到退出阈值的计数。

| 步骤 | 动作 | 退出上限 | 终端有 EVENT 明细 | 累计 ID / 信息增量 / quit |
| --- | --- | ---: | --- | --- |
| 1 | UVM_DISPLAY | 0 | 有 | 1 / 1 / 0 |
| 2 | UVM_COUNT | 0 | 无 | 2 / 2 / 0 |
| 3 | UVM_COUNT | 4 | 无 | 3 / 3 / 1 |

每条进入服务器执行阶段的报告，会先按严重级别和 ID 计数。只有退出上限非零时，UVM_COUNT 才让 quit 增加。负例把第三条设为 UVM_NO_ACTION，三项结果变为 2 / 2 / 0。两次运行都只打印一条 EVENT 明细。比较汇总才会发现差别。ACTION_GUARD 本身使用 UVM_DISPLAY，避免它再改变退出计数。

延伸练习可对照 [FIFO 故障日志](../uvm/faults/async.fault.log)的 297 次失配、298 条错误和 299 条 SB 消息，区分数据比较次数与消息次数。

## 3. 两次预期失配是否都得到处理

打开 [report-catcher.sv](src/report-catcher.sv)、[正常日志](logs/report-catcher.log)和[故障日志](logs/report-catcher-fault.log)。捕获器只注册到当前测试实例。它先检查报告 ID、严重级别，再精确匹配步骤和数据。离开比较段后立即解除注册。

1. 第一次故意让 3C 和 3D 不符。捕获器先记录 CATCH demote，将 ERROR 降为 INFO 后返回 THROW，允许继续处理。默认动作随之调整。终端有一条 COMPARE 信息，退出计数仍为 0。
2. 第二次故意让 44 和 45 不符。捕获器记录 CATCH consume 并返回 CAUGHT。没有调用 issue()，所以该条消息不再走服务器的常规执行路径。COMPARE 的 ID 计数仍为 1。单看终端明细就会遗漏这次预期失配。
3. 正常时第三笔 70 和 70 相等。负例改成 70 和 71，不匹配前两条白名单。该错误保留原级别上报，COMPARE 累计 2，UVM_ERROR 与 quit 都为 1。

找到 UVM Report catcher Summary。两份日志的 demoted UVM_ERROR 和 caught UVM_ERROR 都分别为 1。再查 UVM Report Summary，核对 COMPARE 和 UVM_ERROR 有没有随第三笔变化。如果只按 ID 放过所有 COMPARE，故障运行将丢失这条新错误，审计不会通过。

## 来源与版本

- 中文题目、解释、SV 示例、脚本和故障条件均为平台编写。英文 SAMPLE、CATCH、RESULT 是示例代码产生的观察记录，UVM 汇总和工具输出由本机仿真生成。精读链接仅用于阅读，不参与本实验编译。
- 英文参考源码为 [Accellera uvm-core 2020.3.1](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544)。可对照 [消息宏第 130–158 行](../../content/uvm/core/src/macros/uvm_message_defines.svh)、[报告服务器第 689–787 行](../../content/uvm/core/src/base/uvm_report_server.svh)和[捕获器第 588–666 行](../../content/uvm/core/src/base/uvm_report_catcher.svh)。
- 本机 XSim UVM 1.2 与精读版对宏的处理位置有差异。精读版在宏内同时检查详细程度和动作，本机版本先检查详细程度，报告服务器稍后也会判断 UVM_NO_ACTION。两版都应避免在消息参数里修改验证状态。不能从一条消息没有显示，反推出参数中的函数一定没有执行。

**English source note**

The SystemVerilog examples and Python checks are original teaching materials. Archived transcripts were produced with XSim 2023.2 and its bundled UVM 1.2 library. The linked Accellera 2020.3.1 source is a separate reading reference. The samples exercise report handling without a hardware DUT.
