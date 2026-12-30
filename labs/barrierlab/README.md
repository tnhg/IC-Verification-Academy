# 跨域数据真的到了吗

先比较相同数据在两种时间表上的记录。源侧接受 A1 后，测试台里的源观察进程会等目的端。两个人到场、等待结束、数据到达、硬件允许再发，是四个不同的条件。

这三道课内实验共用项目 cdcbus 的握手 RTL。注错只改课堂测试台中的观察程序，计入 UVM 练习，不新增外部项目。

## 运行

从仓库根目录执行以下命令。前两项只需 Python 3，复跑要求 PATH 中有 XSim 2023.2 的 xvlog、xelab 和 xsim 以及预编译 UVM 1.2 库。

```text
python labs/barrierlab/audit.py
python labs/barrierlab/test_evidence.py
python labs/barrierlab/run.py bar-count
python labs/barrierlab/run.py bar-reuse
python labs/barrierlab/run.py bar-reset
python labs/barrierlab/run.py all
```

单题命令自动跑正常组与故障组。全部运行共用一次编译，在独立的 .build 临时目录中启动 6 次仿真。每次临时编译前固定复制两份原始 RTL 和四份课堂 SV。普通复跑保留最近一次结果到 .build，不改网页归档。维护者确定要更新整套证据时可用 `python labs/barrierlab/run.py all --record`，全部通过后才重写 logs 与 evidence.json。建议先保留旧版本，更新后再跑离线核验。

## 观察顺序

先看 `BAR_SRC` 和 `BAR_DST` 中的轮次、数据、复位代号。每轮只有源侧观察者有权把返回记为完成。检查 `BAR_RETURN` 中的 seen 是否证明该轮已登记到目的端、commit 是否宣布完成，最后再查 `BAR_IDLE`。其中 seen 在返回行是单轮的布尔量，在 RESULT 行是硬件实际交付的累计笔数。

| 题目 | 正常组 | 故障组 | 用于排除误判的证据 |
|---|---|---|---|
| bar-count | 45 ns 才凑齐两端 | 两名源侧观察者在 22 ns 凑齐人数 | BAR_WAIT 先打印当前人数，second_src=1 表示随后会有第二名源侧进程加入。目的端 45 ns 仍核对 A1，但 join=0 |
| bar-reuse | 第二轮在 135 ns 等到 B2 | 首轮通过后持续放行，106 ns 直接返回 | 112 ns 等待数为 0 时，两组都还没登记目的端 B2 |
| bar-reset | 25 ns 旧请求被取消，65 ns 只确认 B2 | 将 25 ns 复位唤醒也视作交付 | 对照 start_epoch 与 epoch，再查 commit，最终虽发出 2 笔，实收只有 1 笔 |

`sent = seen + cancelled` 检查硬件收发和取消的守恒，`committed = seen` 检查累计宣布完成笔数。还要逐轮检查完成时刻与复位代号。前两题故障组最终两条等式都成立，仍有一次同代提前提交 early。末题发生一次跨代误提交 stale。

## 对齐项目与实验

源、目的时钟的上升沿分别是 3+6n 和 4+10n ns。项目 cdcbus 的探针在沿后 0.1 ns 读取稳定值，AFTER 以对应的时钟沿时间标注。本课 fixture.sv 第 13–26 行独立统计源沿握手和目的沿后 0.1 ns 的 received。为了观察更新后的信号，登记与空闲日志在信号变化后 1 ns 打印。两轮非中断传输的例子如下。

| 数据 | 源端接受沿 → 登记 | 目的端交付沿 → 登记 | busy 降低 → 空闲记录 |
|---|---|---|---|
| A1 | 15 → 16 ns | 44 → 45 ns | 99 → 100 ns |
| B2 | 105 → 106 ns | 134 → 135 ns | 189 → 190 ns |

第 63–79 行处理等待返回，第 81–97 行并发执行驱动和独立观察。复位题在 25 ns 明确分开两项操作，拉低硬件 rst_n，并更新代号、调用 gate.reset(1)。复位在 35.5 ns 释放。新的 B2 在 39 ns 被接受、64 ns 到达目的端、117 ns 后源端恢复空闲。屏障不会主动监视 rst_n，也不替硬件传输数据。

遇到 0 等待者时，尝试用原始记录解释是刚好凑齐、已经持续放行、被复位唤醒，还是根本无人进入。单独一条人数快照无法完成这个判断。

## 证据与版本

- [原始 RTL](https://github.com/SarahLakzit/cdc-toolkit/tree/76e466de9ced798251e98cc456a55c2b1005b24a/rtl) 的 req_ack_sync.sv、twoflop_sync.sv 与 [MIT 许可证](https://github.com/SarahLakzit/cdc-toolkit/blob/76e466de9ced798251e98cc456a55c2b1005b24a/LICENSE) 以原始字节存于 vendor。三份文件都有固定校验值。课堂测试台、独立推算脚本和教学内容为本平台新增。
- 源码精读采用 [Accellera UVM 2020.3.1 固定提交](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_barrier.svh#L77-L148) 的 wait_for、reset、set_auto_reset。该版本的行号与 XSim 的预编译 UVM 1.2 不能互换。本课仅在 UVM 1.2 跑了以上调用组合，未实测 reset(0) 或模拟亚稳态概率。
- 日志保存编译、展开、仿真命令和输出，将运行目录和厂商包绝对路径简化。XSim 2023.2 的预编译包触发一条已知 43-4468 RANDC 警告。本组固定发送 A1、B2，没有使用随机化。UVM 报告中正常组无错误，故障组必须恰好出现指定的 BAR_CHECK 错误 1 次。只有两条轨迹都符合预期，命令才打印 PASS。
- audit.py 用双时钟边沿独立推算交付、应答回落和空闲时间，核对全部 BAR 行、RESULT、报告计数、源文件和日志摘要、工具版本与结束状态。test_evidence.py 在内存里故意删改、重排记录、交换两组和混用编译头，要求逐一拒绝。网页逐时刻显示两组日志的原始行号，不能凭工具返回码或汇总计数单独判定。
