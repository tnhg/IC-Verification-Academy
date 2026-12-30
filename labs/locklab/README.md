# 写后回读遇到另一条序列

把同一条序列里先写、后读的动作拆成两笔请求。若加入一个也想改同一地址的后台任务，读回值还对吗？本实验从仿真日志区分请求、获准、引脚受理、读数据和时限。

## 先读测试台

这是平台编写的 UVM 练习，硬件是单个 8 位同步写寄存器，读端直接观察当前值。没有 AXI 或 APB 协议，不另计开源项目。结合 labs/uvm/bridge/tb/tests/axi_lite_seq_lib.sv 第 60–76 行和 axi_to_apb_base_test.sv 第 40、43、49 行学习。原项目顺序启动，课堂额外引入并发，故障只在教学夹具中。

- src/fixture.sv 第 3–7 行是硬件。时钟周期为 10 ns，复位后 6 ns 确认初值为 00。第 141–150 行安排各序列的启动时间。所有序列使用同一个默认 FIFO 仲裁的 UVM sequencer。
- 第 34–54 行在 lock 或 grab 调用前后打印 LCK_WAIT 和 LCK_HAVE。LCK_REQ 在 start_item 之前记录 own 和 blocked，当时不受阻不能证明后续一直不受阻。LCK_GRANT 表示 start_item 已返回。LCK_RELEASE 记录调用 unlock 或 ungrab 之前的时刻。
- 第 69–81 行在下降沿尝试取件。成功后驱动引脚，等上升沿后 2 ns 调用 item_done。失败则打印 LCK_IDLE，隔一周期再试。第 88–107 行在时钟上升沿独立监视 valid 为 1 的访问，打印 LCK_PIN，延后 1 ns 打印 LCK_CHECK。这里的 who 是驱动器提供的跟踪标签，硬件本身无需识别序列名。
- 所有练习只允许一次读，要求最晚在 25 ns 的上升沿读到 A5。若读值和时限同时违反，也只算一笔失败。25 ns 是本题的定向要求，不适用于原版桥接工程。第 153 行检查锁和驱动都收尾，第 157–162 行汇总失败并报 LOCK_CHECK。

## 实测

下表按 LCK_PIN 排列。W 与 R 表示写和读，数字为十六进制。每组首次访问均为 A 在 15 ns 写入 A5。

|练习|正常组|受控故障组|首个原因|
|---|---|---|---|
|lck-pair|25 ns A R A5，35 ns B W 3C|25 ns B W 3C，35 ns A R 3C|17 ns A 提前释放本应覆盖写和读的锁|
|lck-child|25 ns C R A5|35 ns C R A5|17 ns 新建的 C 启动时漏传父序列，20 ns 驱动器取件为空|
|lck-grab|25 ns C R A5，35 ns B W 3C|25 ns B W 3C，35 ns C R 3C|12 ns C 只提交普通请求，排在 B 后方|

子序列题另开分支，在 28 ns 记录读数并释放 A 的锁，便于保留故障组的迟到数据。没有这条释放路径，若 A 单纯等待无父指针的 C 返回再解锁，可能相互等待。紧急读题的正常组在 12 ns 取得 grab 时，A 的写在 10 ns 已经获准，15 ns 仍会到达引脚。没有撤回、取消或第二个待批的锁申请。不能据此推断任意多锁情形的次序。

## 运行与核验

从仓库根目录执行。前三项分别跑一对，all 一次编译后运行六个独立 XSim 进程。最后两项只用 Python 标准库和归档。

```text
python labs/locklab/run.py lck-pair
python labs/locklab/run.py lck-child
python labs/locklab/run.py lck-grab
python labs/locklab/run.py all
python labs/locklab/audit.py
python labs/locklab/test_evidence.py
```

记录使用 Vivado 2023.2 自带 xvlog、xelab、xsim，预编译 UVM 1.2，种子 1。复跑需三个命令在 PATH 中。临时编译目录和最近运行输出位于 .build。仅维护归档时运行 all --record，六份日志全验过才更新。已去掉本机工程和预编译库路径。预编译库的 XSIM 43-4468 randc 位宽警告不涉及本题的定向激励，组件命名检查另有一条 DPI 信息提示。

audit.py 的独立模型按纳秒安排请求，按当前持锁者和父子关系筛选最早可执行的请求，另行推导硬件状态与时限。比对源码摘要、命令和参数、每行事件、锁状态、读值、完成时刻和报告计数。正常组零条错误。故障组各有一笔读回检查失败和一条 LOCK_CHECK 错误。看门狗触发、缺少收尾记录、非预期错误或混用不同构建均拒绝。三组共 6 份归档，test_evidence.py 还验证会拒绝 796 个损坏或混配输入。模拟器退出码为 0 本身不代表检查通过。

## 精读版本

参考 Accellera 2020.3.1 源码的 [仲裁筛选](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequencer_base.svh#L658-L699)、[阻塞与所有权](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequencer_base.svh#L1077-L1116)、[锁请求](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequencer_base.svh#L1124-L1159)。这些行号只对应精读版。课堂的时间点和次序来自 XSim UVM 1.2 实测，不能用某一实现替另一实现承诺全部边界情况。
