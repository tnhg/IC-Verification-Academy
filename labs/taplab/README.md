# 双路监视器与记分板

输入和输出都在动，能证明哪一条观察路径工作正常？本课把同一组时钟沿交给两套观察逻辑。一套在一个进程内读两侧，另一套通过实际 UVM 分析端口发布。先对齐原始输入，再找出出现差异的第一条观察记录。

## 三次对照实验

1. **tap-route 检查终点。** 打开 [连接代码](src/tap-route.sv)。每个端口都应接一个分析 FIFO 和一个计数回调。本题不取走 FIFO 内的数据。故障组只把输出 FIFO 断开，另一条支路仍能收到两笔，直接采样也比对成功。先看 0 ns 的 out_links，再看 15 ns 的 out_seen 和 out_fifo。检查连接数量不能排除接错终点，实际工程还要核对身份。
2. **tap-order 检查同拍顺序。** [两个带后缀的回调](src/tap-order.sv) 在同一拍先后进入，不依靠随机调度。第 2 拍有旧队首，调换输入、输出的发布次序仍能匹配。第 4 拍旧队列为空，故意同时给出输入和同值输出。本协议禁止空队列直通。先核输出应多记一笔意外输出，再把新的请求留在队列里。故障组先调用输入回调，错误地把两者配成一笔。
3. **tap-reset 检查消费者手里的数据。** [预取代码](src/tap-reset.sv) 在有数据且没有其他消费者时调用 get。第 1 拍的 A 被读到 saved，第 2 拍的 B 留在输入 FIFO。第 3 拍复位清掉队中的 B，只有正常组同步清掉预取槽的有效标志。第 4、5 拍重用相同的数据 A。故障组拿旧 A 去比新响应，数据相等，代号不同。真正的新 A 随后又被取到预取槽，两个 FIFO 都空了，消费者仍欠一笔。

|题号|末拍应观察到的结果|受控故障|结束时刻|
|---|---|---|---|
|tap-route|输出回调收到 2，输出 FIFO 深度 2|回调仍为 2，FIFO 深度 0|26 ns|
|tap-order|比较 2，多余 1，待回 1|比较 3，多余 0，待回 0|36 ns|
|tap-reset|预取槽无效，跨代配对 0|预取槽有效，跨代配对 1，数据错误 0|46 ns|

tap-order 两组使用同一笔故意违规的输入。正确发现违规，才算正常轨迹。这里的故障标签描述待验证的检查器。

## 按行读日志

[统一测试台](src/fixture.sv) 第 51–70 行是单进程参考模型。第 72–102 行在每个上升沿驱动观察步骤，首次采样为 5 ns，之后每 10 ns 一次。第 104–126 行给出三组固定向量，第 128–143 行独立核对。所有课堂时刻均以 ns 表示，UVM 报告前缀的时间精度是 ps。

|记录|阅读方法|
|---|---|
|TAP_BEGIN|in_links 和 out_links 是解析后各自的实现端口数量。|
|TAP_PIN|push、pop 表示本拍给定的输入成交和输出有效。无效方向的数据只是占位。IO 表示尝试先发输入，OI 表示先发输出，无效方向跳过。RST 表示复位，不发布。|
|TAP_CALL|I 和 O 是计数分支的实际回调。seen 是当前方向累计次数，不代表 FIFO 当前深度。|
|TAP_RAW|单进程按旧队首先查输出，再登记输入。accepted 等于 paired 加 cancel 加 pending。extra 单独统计没有旧请求的输出。bad 只表示已配对数据不相同。|
|TAP_FIFO|in_seen 和 out_seen 对应两个旁支回调。in_fifo 和 out_fifo 是本拍操作结束时两分析 FIFO 的 used()。|
|TAP_ORDER|将回调队列的配对、多余、待回、数据错误与同拍 TAP_RAW 对照。|
|TAP_RESET|held 表示预取槽有效。held_epoch 为 -1 表示此时没有待比较值。cross 统计请求与响应的复位代号不同的次数。|
|RESULT|三种检查各有一个标志。正常轨迹全为 0，注错只允许命中本题标志与一条 TAP_CHECK。|

## 核实与信用桥原工程的关系

对应 [CreditBridge 固定提交](https://github.com/meetbhadra701-cloud/creditbridge-dv/tree/c619dc283a9b6e49dae6d36e19552d06afe3a28b)。原工程的 [环境连接](../credit/vendor/credit/tb/uvm/tests/cb_env_and_tests.sv#L26-L30) 确实各有两条分支，具体消费者和课堂有区别。

- 输入分给记分板的 input_fifo 与覆盖组件。覆盖组件的 [write 为空](../credit/vendor/credit/tb/uvm/coverage/cb_coverage.sv#L53-L94)，它直接读接口进行采样。
- 输出分给记分板的 output_fifo 和响应器的 observed_fifo。[响应器](../credit/vendor/credit/tb/uvm/agents/cb_credit_agent.sv#L75-L85) 从自己的 FIFO 读数据，按配置延迟归还信用。
- [记分板](../credit/vendor/credit/tb/uvm/scoreboard/cb_scoreboard.sv#L23-L63) 在同一进程读原始接口，先入队后取队首。复位时清空 expected_q 并循环取走 input_fifo 中的项。此版本未见它读取自己的 output_fifo。请勿把 expected_q 的 pending 当成所有 FIFO 的深度。
- [原 RTL](../credit/vendor/credit/rtl/credit_bridge.sv#L55-L62) 由现有队列占用和信用计数决定输出有效。课堂故意制造空队列直通以检验检查器。课堂还增加了 8 位复位代号和显式预取槽，未模拟实际信用归还、keep、last、覆盖与完整 DUT。三项属于自编练习，不增加开源项目数。

原工程 [复位轨迹](../credit/logs/uvm-reset.log#L17-L46) 使用 Verilator 5.052 和 UVM 2020.3.2。第 21–22 行 t=35 的 q 两次为 2，因为 SB_OUTPUT 在取走队首前打印。第 24 行对应的出队完成后尚有 A0000002，t=55 时复位取消了它。第 46 行直接记录收 11、发 10、待回 0。取消 1 笔是按原版采样顺序推算的，日志没有直接打印取消计数，也没有打印这两个分析 FIFO 的深度。原工程 t 标签保持原始格式，不与课堂的 ns 数字对齐。

## 复跑与审计

在仓库根目录执行。前四行只读存档。最后两行要求 PATH 中可找到 Vivado 2023.2 的 xvlog、xelab、xsim。

```powershell
python labs/taplab/audit.py
python labs/taplab/test_evidence.py
python labs/taplab/check_credit.py
python labs/taplab/run.py all --audit
python labs/taplab/run.py tap-order
python labs/taplab/run.py all
```

单题同时运行正常与注错两条轨迹。all 在独立临时目录编译、展开一次并分别启动六个 XSim 进程，固定种子 1。最近一轮输出保存在 .build。维护者使用 all --record 时只有六条均核验通过才更新归档。预编译库的 XSIM 43-4468 是 randc 位宽警告，定向课堂向量没有调用随机化。DPI 组件名称检查提示为信息级。

audit.py 用 Python 独立重建发布顺序、原始队列、旁支计数、FIFO 和预取状态，并核验源码与日志摘要、版本、命令、退出状态、各拍时刻及 UVM 汇总。test_evidence.py 在内存中修改证据，要求错误输入被拒绝。check_credit.py 单独核查真实工程中引用的六个源文件，以及复位日志中的载荷、last、队列深度与取消量。

## 版本界限

课堂实跑使用 XSim 预编译 UVM 1.2。精读固定在 Accellera 2020.3.1 的 [连接解析](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_port_base.svh#L837-L897)、[带后缀的实现端口](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_tlm_defines.svh#L526-L535) 与 [flush](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/tlm1/uvm_tlm_fifos.svh#L215-L239)。2020.3.1 源码另有失效进程清理和阻塞读者检查。本课没有安排并发阻塞读者，不用这六次仿真证明不同库版本对阻塞读者的行为一致。
