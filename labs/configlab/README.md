# 双通道配置台

## 情境演练

一台双通道工装要给两个目标分别发送测试字节。正式使用前，先在仿真中检查虚接口分配、发送动作和接收位置。两组真实的 SystemVerilog 接口实例 link0、link1 代表工装的两个出口。测试组件叫 uvm_test_top，下面有 drv0 和 drv1。每个驱动器通过一个 virtual lane_if 句柄接触实际信号。接收端在上升沿独立记录 valid 为 1 的数据。约定 5 ns、15 ns 为前两个采样点。

四次检查从初次接线到运行中切换，使用同一份测试台。每次从干净的仿真进程开始，前一题的设置不会带到下一题。每题又有正常和故障两个版本。用来表示通道号的 0 或 1 是十进制，字节 A5、3C、31、72 按十六进制读。

1. **先确认每根线接的是谁。** 让 drv0 发 A5，drv1 发 3C，中间错开一个时隙。检查 [cfg-route](src/cfg-route.sv) 的两次设置。两次读取都成功时，也要逐一确认实际接受的通道。
2. **更换接线时先做类型检查。** 这一次要求 drv0 走 1 号通道，原句柄还在 0 号。打开 [cfg-type](src/cfg-type.sv)，看整数编号和真实接口有什么区别。查询失败就禁止发送，接收端应保持安静，检查器仍须发现预期字节没有到达。
3. **保持接线，改发送内容。** [cfg-handle](src/cfg-handle.sv) 比较先前复制的字节、先前拿到的对象和新读到的对象。让发布方原地改字段，或换一个新对象，观察旧读者实际发出去什么。
4. **完成第一笔再改线。** [cfg-refresh](src/cfg-refresh.sv) 让 drv0 连续服务两个出口。第一笔完成后在 10 ns 等待通知，12 ns 改配置。先预测刚醒来时的缓存，再核对 15 ns 的接收位置。

这个工装只模拟字节传输，接口没有反压。没有外接开发板、实际器件烧录、应答或数据持久化。四题为平台自编的课堂微实验，不增加外部项目数。

## 如何定位第一处偏差

[共用代码](src/fixture.sv) 先把 physical0、physical1 交给测试类。测试类通过 put_lane 调用 lane_db::set，驱动器在 read_lane 中调用 lane_db::get。lane_db 是 uvm_config_db#(virtual lane_if) 的类型别名。CFG 前缀为教学台在这些关键点打印的结构化事件，不包含顶层两个启动键的完整访问历史。它们也不是工具自动生成的数据库跟踪。

| 事件 | 重点字段 | 约定 |
|---|---|---|
| CFG_BEGIN | fault | 0 为正常，1 为已知故障 |
| CFG_SET | who、target、key、kind、value | who 是写入者的完整路径，target 是相对路径。kind=lane 表示真实虚接口句柄，kind=int 表示整数。 |
| CFG_CACHE、CFG_EXISTS | cached、lane、int | 先前的接口编号，以及按两个类型查询是否存在条目。 |
| CFG_GET | who、key、kind、ok、cached | who 为读取组件完整路径。先检查 ok，再看缓存。cached=0 在接口查询时表示 0 号口。 |
| CFG_EDIT、CFG_VIEW | saved、cached、fresh、same | saved 是已复制的字节，cached 与 fresh 是两个句柄所见字段值，same 表示句柄是否相等。 |
| CFG_WAIT | stage、cached | armed 表示开始等待，wake 表示任务已返回。二者都记录当时的缓存。 |
| CFG_DRIVE、CFG_BLOCK | who、lane、data 或 reason | 区分确实驱动和查询失败后禁止驱动。 |
| CFG_PIN | lane、data、hits | 接收端在时钟上升沿实际采到的数据及该通道的累计次数。 |
| RESULT | hits0、hits1、last0、last1 | 零次接收时 last 初值仍为 00，不能据此推断收到过字节 00。 |

## 复跑与核验

在平台根目录运行以下命令。使用 Python 3.10 或更高版本。离线审计只需要标准库。重新仿真还需要在 PATH 找到 Vivado 的 xvlog、xelab 和 xsim。

```text
python labs/configlab/audit.py
python labs/configlab/test_evidence.py
python labs/configlab/run.py cfg-route
python labs/configlab/run.py cfg-type
python labs/configlab/run.py cfg-handle
python labs/configlab/run.py cfg-refresh
python labs/configlab/run.py all
```

运行脚本在隔离的临时目录里编译 [fixture.sv](src/fixture.sv)，该文件按顺序包含四个测试类。每次选择单题时复用同一展开快照跑正常与故障两次。选择 all 时八次启动共享一个快照。种子固定为 1，运行时通过参数文件传递 UVM_TESTNAME，故障版增加 FAULT。复跑输出在 .build/，不会改写 logs/。维护者可用 `all --record` 在八份实测均核验通过后重新归档。

[核验逻辑](audit.py) 按计划独立推导每个事件的值与次序，按驱动时间计算下一个有效采样沿，校验两端累计次数。另查源码摘要、展开快照、退出码、实跑参数、结束时间、报告 ID 与严重度。正常组必须无错。负例必须在预定时刻恰好触发一次 [CFG_CHECK]，正文也要符合对应正常组的目标。两组都符合上述要求，脚本才输出 `PASS <id>`。日志只标准化换行和去除本机路径，保留 XSim 预编译 UVM 包中宽 randc 的提示，本题不使用随机约束。

| 题目 | 正常实测 | 负例实测 |
|---|---|---|
| cfg-route | [0 号 A5，1 号 3C](logs/cfg-route.log) | [1 号先 A5 后 3C](logs/cfg-route-fault.log) |
| cfg-type | [1 号收到 3C](logs/cfg-type.log) | [读取失败，两个通道都无采样](logs/cfg-type-fault.log) |
| cfg-handle | [0 号收到 72](logs/cfg-handle.log) | [旧句柄发出 31](logs/cfg-handle-fault.log) |
| cfg-refresh | [唤醒后再读，第二笔到 1 号](logs/cfg-refresh.log) | [只等待，第二笔仍到 0 号](logs/cfg-refresh-fault.log) |

## 版本

实跑使用 XSim 2023.2 随附的 UVM 1.2。中文源码课参考 [Accellera UVM 2020.3.1 固定提交](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544)。课程沿公开方法解释两者的关联，源码行号只适用于精读材料。
