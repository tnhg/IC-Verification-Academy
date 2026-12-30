# 在真实双时钟 FIFO 上运行一条虚拟序列

这个课堂实验复用 uvm-async 的两个 RTL 文件、fifo_if、fifo_pkg 及其包含的原始测试台类。上游目录在 labs/uvm/async，提交 00e88d7953ab3ec5e8b3f91d53b68b8742597903，许可见该目录的 LICENSE。没有修改那里的一行代码。此处换用自编顶层、确定性时钟和复位、有限写读序列和一条负责调度的虚拟序列。复用了上游环境中的两个 sequencer、驱动器、监视器和原计分板。没有启动上游随机测试，也未接入它的 SVA 或额外项目探针。此实验不单列为新项目。

## 重跑

仓库根目录使用 Python，仿真工具为 Vivado Simulator 2023.2 及预编译 UVM 1.2。将 xvlog、xelab、xsim 所在目录放入 PATH。

```text
python labs/vseqlab/run.py vsq-ready
python labs/vseqlab/run.py vsq-join
python labs/vseqlab/run.py vsq-stop
python labs/vseqlab/run.py all
python labs/vseqlab/run.py all --audit
python labs/vseqlab/test_evidence.py
```

每道题都重新编译一次，分别实跑正常和故障两条轨迹。all 共用一次编译跑六条。只有两条轨迹都准确且故障被检出，才打印 PASS 和 negative_control=detected。默认只写 .build。最后两条命令只读归档，无需仿真器。维护者可用 all --record 重建整套日志与摘要。归档去掉本机路径和行尾空格，统一为 LF，保留命令、构建记录与退出码。UVM 包的 XSIM 43-4468 是既有 RANDC 警告，课堂输入均为定值。额外警告、错误或缺失事件会导致核验失败。

## 先读哪一段

1. src/fixture.sv 第 127–138 行把两个真实 sequencer 句柄交给 plan。协调层不向自己的 sequencer 发 item，所以调用 plan.start(null)。第 79–101 行是共同的协调和恢复逻辑。三个 vsq-*.sv 按不同策略执行子序列。子序列分别指定 writes 或 reads，并传 this 建立父子关系。
2. 本课写时钟周期 10 ns，读时钟周期 16 ns。两个时钟初值都为 0，22 ns 放开复位。31 ns 开始调度。fifo_if.sv 的时钟块在沿前 1step 采样，驱动输出在沿后 1 ns 更新。课中只有一笔 A1。写驱动 45 ns 通知 item_done，55 ns 才实际收写。
3. 原始 async_fifo.sv 第 90–94、106–107 行控制读端的空状态，sync_2ff.sv 第 25–26 行为两级同步。写指针经 56、72 ns 两拍同步。88 ns 上升沿更新读端空寄存器，沿前采样仍看到空。104 ns 的读时钟块首次采到非空，105 ns 请求发往读 sequencer。驱动 136 ns 通知结束，152 ns 接受读。
4. VSQ_DONE 是子序列的 finish_item 已返回。VSQ_WRITE 与 VSQ_READ 在真实端口的上升沿采样。VSQ_VISIBLE 是读域监测时钟块首次看到非空的时刻。VSQ_RETURN 是协调序列已返回。读写子序列及其父序列结束都不能替代数据被硬件取走的证据。
5. VSQ_RULE 只检查题目要求。want 是规则期望，got 是实际判定或观察值，bad 表示两者不符。第一次错误在这一行保存，恢复流程不抹去历史。250 ns 调用 check_phase，总结原项目的监视器、计分板和额外的时序规则。350 ns 为超时保护。所有课堂负例只有一条 VSQ_CHECK 错误。所有轨迹都有一次实写、一次有效读与一次计分板匹配。

## 三个对照

- vsq-ready 要求第一笔读尝试就成功。故障组在 46 ns 发出早读，88 ns 被空标志拒绝，89 ns 记录错误并安排恢复。原工程专门统计空读，允许测试主动制造它。本题的首次读要求只属于课堂计划。故障组读侧覆盖达到 100%，仅说明多命中了空读条件。
- vsq-join 用两条有限子序列。故障组用 join_any，在 45 ns 宣称两者都完成。正常组用 join，等到 136 ns。记录声明后，两组都显式等待有限读者完成，所以最后均有正确的读回。原工程 fifo_seqs.svh 第 38 行读序列永久循环，不能机械改成 join。
- vsq-stop 在读者开始取授权之前让它等待。62 ns 显式 kill，63 ns 观察到 UVM_STOPPED。故障组把命中两种终态中的任一种都视为正常完成。两组都启动新的恢复读者。没有演示取消已经交给 driver 的 item，也没有声称 kill 会撤销 DUT 接收的交易。

## 独立核对

audit.py 校验原工程 11 份文件的版本和字节摘要，以时钟关系逐项重建采样和调度顺序，核对原项目监视报告、真实计分板匹配数、读空数量和 UVM 报告。控制逻辑的证据来自本机 XSim 1.2。源码精读采用 Accellera 2020.3.1 的 uvm_sequence_item.svh 和 uvm_sequence_base.svh。新版对意外终止父进程等情况还有额外保护，本课只验证显式调用 kill 的行为。
