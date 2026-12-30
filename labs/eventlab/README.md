# 事件回放实验

同一个测试台在 5 ns 和 15 ns 各发布一次通知，携带字节 A5 和 3C。三道题分别改变等待方式、历史保存和轮次清理。所有字节按十六进制读取，时间按十进制纳秒读取。

本模块是平台编写的 UVM 课堂实验，不计入外部开源项目。它没有实例化硬件，也没有向真实设备发中断。关联的外部项目为 `uvm-spi`，可从监视器和测试类追到真实的事件池调用。

## 复跑

使用 Python 3.10 或更新版本。真实仿真要求 PATH 上有 Vivado 2023.2 的 xvlog、xelab 和 xsim，并使用随工具分发的 UVM 1.2。以下命令从仓库根目录执行。

```text
python labs/eventlab/run.py evt-slice
python labs/eventlab/run.py evt-data
python labs/eventlab/run.py evt-reset
python labs/eventlab/run.py all
python labs/eventlab/audit.py
python labs/eventlab/test_evidence.py
```

单题命令编译一份快照，运行正常与故障各一次。`all` 共用一次构建，再执行六次仿真。`+CASE` 选择场景，故障组额外启用 `+FAULT`，种子为 1。脚本在本目录 `.build` 下隔离构建并保留最近一次输出。普通复跑不覆盖归档。只有维护者执行 `python labs/eventlab/run.py all --record` 才会在六份结果全部符合预期后更新归档及散列。

`audit.py` 只读归档，不依赖 XSim。也可运行 `python labs/eventlab/run.py evt-reset --audit` 离线核对某一题。`test_evidence.py` 在内存中损坏若干日志，测试对错误时间、遗漏、重复、错误字段、报告计数和正常故障组互换的拒绝能力。

## 三组实验

| 场景 | 正常组 | 故障组 |
| --- | --- | --- |
| evt-slice | 5 ns 在发布后立刻调用 wait_ptrigger，当场返回，6 ns 读到 A5 | 同位置换成 wait_trigger，9 ns 仍未返回，15 ns 被第二次通知唤醒，16 ns 读到 3C |
| evt-data | 每次发布返回后立即保存当时的字节，20、21 ns 分别取出 A5、3C | 没有保留历史，20、21 ns 两次直接读取事件最新值，都得到 3C |
| evt-reset | 8 ns 清事件状态，10 ns 调用 wait_on，15 ns 返回，16 ns 读到 3C | 跳过复位，10 ns 已满足上一轮的 on 状态，提前返回，11 ns 读到 A5 |

- `evt-slice` 把第一次 trigger 与等待放在同一顺序线程，用程序次序固定先后。9 ns 是检查是否已返回的独立时限，它本身不会唤醒或杀掉等待者。保留第二次通知，才能看到超时后等到别的数据。若两个线程同时争用，调度次序可能改变现场。
- `evt-data` 每次发布都新建独立对象。正常组在存储队列里保存 8 位值，故障组读取事件保留的句柄。两次读数都发生在第二次发布之后。这个实验没有调用 wait 方法，wakes=0 满足计划。
- `evt-reset` 只在无人等待的边界调用 reset()。它改变测试台事件对象，不操作 DUT 复位脚。这里用 has_data 表示 get_trigger_data() 的返回句柄非空，不代表新一轮已经发生。
- 带等待的两题在返回后固定等 1 ns 再读取，避开 trigger 函数内部的调度差异。场景特意确保这 1 ns 内没有新的触发。若真实环境中有密集通知，应逐笔保存所需信息，不能照搬这段观察延时。
- run_phase 等到并行分支全部结束，额外等 1 ns 后才结束两组等待场景。不同返回时刻会导致两份日志的 end_ns 不同。100 ns 顶层看门狗只用于检测场景卡死。这三题都不应触发它。

## 现场证据

| 标签 | 来源及含义 |
| --- | --- |
| EVT_PULSE | 共用测试台第 29–34 行，生产者即将调用 trigger |
| EVT_WAIT / EVT_WAKE | 题目文件中的等待调用入口，以及共用测试台第 50–56 行的返回记录 |
| EVT_READ | 第 43–48 行，手上实际取到的字节和累计次数 |
| EVT_DEADLINE | 第一题 9 ns 时是否仍未醒来 |
| EVT_STORE / EVT_FETCH | 第二题每次保存后的队列深度与两次取数方法 |
| EVT_STATE / EVT_ARM | 第三题清状态前后的 on 和数据句柄存在性 |
| RESULT / EVT_CHECK | 第 70–88 行，接收时刻和结果与独立目标比较 |

`run.py` 只有在两组均符合预期时才输出 `PASS <id>`。故障组必须出现一条且仅一条 EVT_CHECK，正常组必须没有 UVM 错误。日志包含命令、退出码、工具版本、全部源文件 SHA-256 以及事件记录。换行统一为 LF，本机临时目录和工具路径前缀已去掉。归档还由 `evidence.json` 做逐份散列核对。`audit.py` 独立推演每条动作的时间、方法、数据和顺序，核对完整的 UVM 汇总及退出时刻。编译期允许随附 UVM 包对大位宽 randc 给出 `XSIM 43-4468`。本实验没有使用 randc。

## 源码版本边界

- [Accellera 2020.3.1 的等待实现](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_event.svh#L124-L157) 从第 149 行起先检查 m_event.triggered，普通 wait_trigger 从第 135 行直接等待新触发。
- [事件复位](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_event.svh#L323-L330) 会将 trigger_data 恢复为可配置的默认数据，再执行基类复位。课堂实际使用的 XSim 2023.2 UVM 1.2 在 `data/system_verilog/uvm_1.2/xlnx_uvm_package.sv` 第 11076–11084 行重置事件状态，派生事件没有对应的清数据覆盖。归档 evt-reset.log 第 67 行确实是 on=0、has_data=1。
- [触发和最新值](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_event.svh#L366-L402) 在精读版先写入数据再触发内部事件。此安装的 UVM 1.2 在第 11150–11169 行先触发内部事件再写入数据。实验不依赖同一时间片内另一个线程读取字段的先后次序。
- 实际项目入口为 `labs/uvm/spi/TB/tests/basic_test.sv` 第 66–78 行及 `TB/irq/irq_monitor.sv` 第 19、26–43 行。项目只用事件唤醒测试，逐笔记录另外通过 analysis port 送往计分板。本实验没有重跑或改写该外部项目。
