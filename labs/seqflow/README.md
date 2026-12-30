# 从序列到驱动器

三道课堂实验运行在 XSim 2023.2 自带的 UVM 1.2 上。每题都有真正的 uvm_sequence、uvm_sequencer 和 uvm_driver，通过 seq_item_port 和 seq_item_export 连接。第一题关注授权，第二题对照接口握手，第三题关注响应关联。它们是独立教学程序，不增加开源项目数量。

## 本机复跑

在最终平台的仓库根目录使用 Python 3.10 或更高版本，将 Vivado 的 xvlog、xelab、xsim 加入 PATH。脚本只依赖 Python 标准库。

```text
python labs/seqflow/run.py seq-arb
python labs/seqflow/run.py seq-done
python labs/seqflow/run.py seq-id
python labs/seqflow/run.py all
python labs/seqflow/audit.py
```

每题只编译一次，随后从同一快照分别启动正常与故障仿真。只有第二次传入 FAULT。两次的时序、数据和 UVM 报告都符合预测才输出 PASS。negative_control=detected 表示故障组精确触发了这一题的指定错误。编译失败、超时和任意其他错误都不能替代该证据。

最新运行日志写到 .build/，只有显式加 --record 才会在两次验证都成功后改写存档。audit.py 可离线复核六份存档，也可追加单个题目 ID。程序检查源代码摘要、命令、测试名、每一步的值与顺序、结束时间、报告摘要和故障报错时刻。每题都设置 100 ns 超时保护，避免实验卡死。

## 第一题 · 仲裁时谁在等待

打开 [seq-arb.sv](src/seq-arb.sv)、[正常日志](logs/seq-arb.log)和[故障日志](logs/seq-arb-fault.log)。数字 10、90 都是十进制优先级，实验借用 data 字段表示请求身份。

| 时间 | 请求与仲裁 | 正常组 STRICT_FIFO | 故障组 FIFO |
| --- | --- | --- | --- |
| 1 ns | 第一条序列调用 start_item | 10 等待 | 10 等待 |
| 2 ns | 第二条序列调用 start_item | 90 等待 | 90 等待 |
| 10 ns | 驱动器开始取第一笔 | 90 获授权 | 10 获授权 |
| 11 ns | 驱动器通知完成，再取下一笔 | 10 获授权 | 90 获授权 |
| 12 ns | 两条序列均已完成 | 顺序符合要求 | ARB_ORDER 报错 |

先对照 REQUEST、GRANT 和 TAKE。普通 FIFO 优先处理先到的合格请求，严格模式先比优先级，优先级相同才比较排队顺序。普通 FIFO 本身合法，故障条件是本题要求高优先级先行，却配置成了普通 FIFO。本例没有验证锁、无关序列或抢占正在执行的事务。

## 第二题 · 一笔数据何时算完成

打开 [seq-done.sv](src/seq-done.sv)、[正常日志](logs/seq-done.log)和[故障日志](logs/seq-done-fault.log)。课堂接口使用 ready 和 valid 在时钟上升沿共同为 1 的规则。接收计数来自独立的时钟沿观察逻辑。

- 10 ns 的下降沿送出数据 5A，15 和 25 ns 接收方尚未准备好。
- 30 ns 拉高 ready，35 ns 才发生有效接收。正常驱动器在随后 40 ns 的下降沿撤销 valid 并调用 item_done。序列从 finish_item 返回，看到的接收次数为 1。
- 故障组在 10 ns 就发出完成通知，序列当时看到 0 次接收。测试继续等到驱动器真正收尾，从而证明数据最终仍被接收。这次失败定位的是错误的完成时机。

本题约定完成通知代表接口已经接收。工程中也可由驱动器先缓存请求，稍后返回响应，下一题正好展示另一种约定。检查规则要与接口和驱动器的契约一致。

## 第三题 · 响应先到却后取

打开 [seq-id.sv](src/seq-id.sv)、[正常日志](logs/seq-id.log)和[故障日志](logs/seq-id-fault.log)。请求编号为十进制，响应数据为十六进制。驱动器为每笔请求独立构造响应，调用 set_id_info 复制序列与事务编号，再调用 item_done 表示已经保存请求所需信息。

| 时间 | 驱动器发送 | 正常组读取 | 故障组读取 |
| --- | --- | --- | --- |
| 5 ns | 22 / A2 | 等待 11，22 保留在队列里 | 取出 22 / A2 |
| 8 ns | 11 / A1 | 先取 11 / A1，再取 22 / A2 | 取出 11 / A1 |

第一条 get_response 指定编号 11 时，会等待对应响应并只删除匹配项。负例省略编号选择，导致按到达顺序误配。按到达顺序读取也可以使用，前提是消费方随后按响应编号正确关联。本实验的事务编号属于 UVM 对象元数据，不依赖某种总线的 ID 引脚。

## 资料和版本

中文讲解、SV 课堂代码与 Python 审计程序由平台编写。日志中的 REQUEST、ACCEPT、READ、RESULT 等英文标签是示例自行输出的观察点，UVM 摘要和编译信息来自真实仿真。存档使用 -sv_seed 1。课堂输入采用显式值，避免把概率变化误当作激励时序变化。预编译 UVM 库的 XSIM 43-4468 提示宽 randc 将按 rand 处理，本实验没有随机化。程序仅放行这一项已知库警告。

固定英文精读参考为 [Accellera uvm-core 2020.3.1](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544)。可对照 uvm_sequencer_base.svh 第 765–788 行、uvm_sequencer.svh 第 315–353 行、uvm_sequencer_param_base.svh 第 297–334 行。参考源与实际运行的 UVM 1.2 版本有别，阅读时按方法名对照。

**English source note**

The testbenches, paired fault scenarios and checks are original teaching examples. XSim 2023.2 with UVM 1.2 produced the archived transcripts. Accellera 2020.3.1 is a separate source-reading reference.
