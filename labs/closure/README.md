# 用 34 笔桥接器记录规划下一轮补测

本实验复用 [AXI4-Lite 到 APB 桥](../uvm/bridge/rtl/axi_to_apb_bridge.v)的实际 RTL、[AXI 接口](../uvm/bridge/tb/if/axi_lite_if.sv)、[APB 接口](../uvm/bridge/tb/if/apb_if.sv)和[被动检查器](../uvm/checks/bridge.sv)。仓库项目固定在 [7ce5eb1](https://github.com/Shreyas-Pattar/axi4-lite-to-apb3-uvm-verification/tree/7ce5eb190bba83329d91e0daaacbb96f9e9a0db6)。[基线](../uvm/logs/bridge.log)来自 UVM 回归。补测使用独立的 [SV 测试台](tb.sv)，只增加原项目的验证证据，不计作新的开源项目。

## 先猜最少还要跑几笔

在基线日志搜 BRIDGE_TRACE。一行对应一笔完成并通过引脚检查的事务。把 write 分成读 0 和写 1，把 err 分成成功 0 和注入外设错误 1，再把 wait 分为 0、1–3、4–8 拍。等待区间取自原项目的 [apb_seq_item.sv](../uvm/bridge/tb/seq_items/apb_seq_item.sv)。这里统计的是本练习定义的交叉覆盖点，不是仿真器的代码覆盖率。

| 操作与响应 | 等待 0 拍 | 等待 1–3 拍 | 等待 4–8 拍 | 小计 |
| --- | ---: | ---: | ---: | ---: |
| 读成功 | 6 | 8 | 5 | 19 |
| 读错误 | 0 | 1 | 0 | 1 |
| 写成功 | 4 | 5 | 4 | 13 |
| 写错误 | 1 | 0 | 0 | 1 |
| 合计 | 11 | 14 | 9 | 34 |

基线命中 8/12 格，14 写、20 读、90 拍 APB 等待。第 12 笔是等 1 拍的读错误，第 27 笔是零等待写错误。err=1 表示外设有意返回 PSLVERR，桥正确转发 SLVERR 也属于测试通过。不能把它当作验证器本身出错。

每个候选只发一笔，所以补全 4 个空格至少要 4 笔。试着先在纸上选出一套，再替换其中一笔，看看是否还能达到 12/12。

## 运行和离线核验

在仓库根目录用 Python 3.10 或更新版本执行。仿真需要 PATH 中能找到 Vivado 的 xvlog、xelab 和 xsim。存档实际使用 XSim 2023.2。

```text
python labs/closure/run.py close-r0
python labs/closure/run.py close-r0 --fault
python labs/closure/run.py all
python labs/closure/run.py all --fault
python labs/closure/audit.py
```

- 正常运行先输出检查器实测的 BRIDGE_TRACE，再输出 PASS 和场景 ID。每个候选使用单独的 XSim 进程，编号各自从 1 开始。合并时保留场景 ID，不能按 n 去重。
- 使用 --fault 只把临时副本中的 RESP_SLVERR 编码从 10 改成 00。只有观察到同一笔完成时 PSLVERR=1、错误响应 00，且原被动检查器以 PROBE_FAIL response mapping 停止，才会输出 DETECTED 和场景 ID。故障日志中没有成功的 BRIDGE_TRACE，不能并入覆盖统计。
- all 对当前模式只编译一次，再为各候选独立启动快照。复跑日志存到 .build/ 下。加 --record 才会更新通过核验的存档。run.py 加 --audit 可以按相同命令格式读取归档而不启动 XSim。
- audit.py 不需要仿真器。它会核对原项目文件和基线记录的摘要，把 34 行事件与 UVM 记分板的每笔方向和地址配对，再核对各候选的源文件、实参、时序、读写数据、错误响应、收尾状态和故障证据。无参数时还会按实测记录枚举最小补测集。

## 跟踪第一个长等待读错误

打开 [close-r4 正常记录](logs/close-r4.log) 与[故障记录](logs/close-r4-fault.log)，从 REQUEST 开始对照。

1. 125 ns 完成 AXI 请求握手。135 ns 的 SETUP 建立了 APB 选择和地址。建立阶段不计入等待。
2. 145、155、165、175 ns 的访问沿同时满足 PSEL、PENABLE 为高且 PREADY 为低，等待计数恰好是 4。被动检查器逐拍核对方向和地址，写操作还核对全字节选通和数据。
3. 185 ns 的 COMPLETE 记录 PREADY=1、PSLVERR=1。读数据使用原[从端模型](../uvm/bridge/tb/agents/apb_slave_driver.sv)对未写地址给出的 DEADBEEF。测试台检查本 RTL 在报错时仍会转发采样的 PRDATA。这个值只能用于追踪实现，收到 SLVERR 的上层不能把它当作成功读回的数据。
4. 190 ns 是下降沿观察点。外设已撤掉错误和读数据，此时可查看桥锁存的响应。正常时 RRESP=10。195、205 ns 两个上升沿保持 RREADY=0，响应及数据必须稳定。215 ns 才接受响应。这两拍 AXI 背压不计入此前 APB 的 4 拍等待。
5. 故障副本在 190 ns 已显示 00，195 ns 原检查器报错并中止，BRIDGE_CHECK 中 n=0、pending=1。正常副本则记录 n=1、pending=0，再检查两个空闲沿，排除重复响应。

## 对照七个候选

| 候选 | 正常日志 | 故障日志 | 对基线的作用 |
| --- | --- | --- | --- |
| close-r0 | [读 0 拍](logs/close-r0.log) | [错误映射](logs/close-r0-fault.log) | 新增读错误零等待 |
| close-w3 | [写 3 拍](logs/close-w3.log) | [错误映射](logs/close-w3-fault.log) | 新增写错误短等待 |
| close-r2 | [读 2 拍](logs/close-r2.log) | [错误映射](logs/close-r2-fault.log) | 与基线第 12 笔同格 |
| close-w4 | [写 4 拍](logs/close-w4.log) | [错误映射](logs/close-w4-fault.log) | 新增写错误长等待 |
| close-r8 | [读 8 拍](logs/close-r8.log) | [错误映射](logs/close-r8-fault.log) | 新增读错误长等待 |
| close-w0 | [写 0 拍](logs/close-w0.log) | [错误映射](logs/close-w0-fault.log) | 与基线第 27 笔同格 |
| close-r4 | [读 4 拍](logs/close-r4.log) | [错误映射](logs/close-r4-fault.log) | 与 close-r8 同格 |

两种最小选择都包括 close-r0、close-w3、close-w4，另选 close-r4 或 close-r8。加上基线共 38 笔、12/12 格。若全选则为 41 笔，覆盖格数相同。4 拍更靠近区间分界，8 拍检验当前等待上界。选择时应说明除格数以外还想检查哪类风险。

## 结论边界

基线和补测均限定 32 位字对齐、单笔在途、写地址与数据同时发出、全字写。补测另外检查两拍响应背压。这里没有验证独立 AW/W 到达、部分字节写、错误写入后的存储副作用、任意长度背压或复位打断。12/12 仅说明这张交叉表每格都有证据，不能据此签核完整协议。
