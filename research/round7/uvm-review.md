# 第七轮 UVM 候选复核

## 检索与排重

先复看[既有项目筛选记录](../筛选记录.md)和[首批 UVM 项目说明](../../labs/uvm/README.md)。[第六轮的 46 个名称](../round6/uvm-search.json)是待复核线索。ALU、AXI4-Lite 到 APB3 桥以及异步 FIFO 等旧项目不重复入库，早先因计分板无有效比较、名称不一致或工程未完成而淘汰的项目不按新线索录取。

[补充检索](uvm-search.json)从 GitHub 读取包含 XSim、UVM、scoreboard 等关键词且带 MIT 标记的前 50 个名称。按 owner/repo 转小写去重，和第六轮 UVM 检索重名 4 个，两个列表的并集为 92 个。与前六轮全部来源的 941 个名称比较有 10 个重名，单独加入这次检索净增 40 个。同期其他方向仍需用 [count.py](../count.py) 取全局并集。该数字未对改名、同源派生库做身份推断。

[候选快照](uvm-snapshots.json)含 27 个仓库，其中 21 个来自第六轮名单，另 6 个来自这次补充。记录 ZIP 注释里的 40 位提交号、原始下载 SHA-256、文件数和许可线索。以提交号再次下载 10 份，核对每个文件的内容与初次快照完全一致。两份 ZIP 的打包目录名可以不同，因此分别记录哈希。许可字段只代表排查线索，最终采用的上游文件单独核对了原文和版权信息。

本轮开始仿真流程的候选有 7 个，其中 1 个采用，6 个未采用。其余 20 个中，6 个未确认适用许可，1 个未发现常见 HDL 文件，13 个仅做文件初查。未运行的项目没有通过结论。

## 入选的项目

[井字棋引擎](https://github.com/NnennaN123/uvm-tictactoe-verification/tree/9ece07f4ea9d29547b73c478fb0d2c473f242120) 的原始 18 个文件完整保存在 [vendor/ttt](../../labs/ttt/vendor/ttt/)。[MIT 许可](../../labs/ttt/vendor/ttt/LICENSE) 和 [SHA-256 清单](../../labs/ttt/source.json) 可离线核对。原版 docs/SPEC.md 为空，验证依据采用接口注释、定向测试和独立规则模型。平台改为在临时目录调用 XSim，保留文件列表、顶层、激励和九个故障变换。

[正常日志](../../labs/ttt/logs/ttt.log) 记录 4 个 UVM 用例分别完成 2、48、500、548 次检查，和纯 SV 用例的 23 次比较。另有 [平台独立探针](../../labs/ttt/logs/probe.log)，从引脚到达 5478 个棋面并核对非法脉冲的两种初始状态。计入六项。工具启动测试不计数。[九个变体](../../labs/ttt/README.md)的定向和随机测试合计 18 项计数均复现，定向检出 9 个，随机检出 6 个。原版正常覆盖率均与手工重建吻合。拒绝格子 8 的故障版本中，工具输出与排除清盘的独立交叉统计有一格的差别，文档列出两种数值。

## 未采用的实测记录

下列为本机 XSim 2023.2、UVM 1.2 的观测。不同工具或不同提交可能有不同结果。原入口期望其他仿真器时，按原始编译列表转成等价的 xvlog 与 xelab 调用，不去掉断言或约束。Windows 启动器会将未引用的等号拆开，测试名和参数通过 XSim 的参数文件传递。每段[日志摘录](uvm-evidence/)只保留判定所需的行，移除临时路径。EXIT 记录工具退出码，另查 UVM 严重度、计数和结束证据。

| 固定版本 | 判定依据 |
|---|---|
| [分组交换机](https://github.com/Mahendr99ar/pkt-switch-uvm/tree/1926ec6d5063670a9f9b1bb564d6c15cb06fa4c7) | [定向与回归摘录](uvm-evidence/switch.log)显示 Icarus 11 两种参数各通过 720 包。XSim 前四项通过，sw_permute_test 在 45 ns 的端口 3 序列触发 RAND 致命错误。仿真器退出码为 0，上游脚本汇总 44/44 格全满仍返回失败。 |
| [PRBS 串行链路](https://github.com/Mahendr99ar/prbs-serdes-uvm/tree/c2804774b5008e1872229f282e73d00ba458c036) | [运行摘录](uvm-evidence/prbs.log)显示 Icarus 三种模式通过，原版 UVM 三个用例各跑 0、3、7 比特延迟，九组均完成。[54 个检查点](uvm-evidence/prbs-trace.json)合计 120000 比特，计分板累计误码 411。受控失锁后会重新清零，注入总数与检查点累计值的口径不同。 |
| [APB 到 AXI4-Lite](https://github.com/jaya1240/apb-to-axi4-lite-bridge-uvm/tree/053b603b308499afdb57a8fbf9314ec6e0be2f46) | [编译记录](uvm-evidence/apb.log)显示找不到 rtl/apb_if.sv。快照中的扁平结构和脚本目录不符。没有移动文件让它通过。 |
| [APB 从机](https://github.com/archanal156/APB_Slave_Verification_UVM/tree/ced536c0c4c4046f2a2f4c3fbb18825498f8c33d) | [test1 日志](uvm-evidence/apb.log)有四次读数据不符，UVM_ERROR 为 4。 |
| [APB 寄存器组](https://github.com/Raushan-kumar0/apb-uvm-verification/tree/35d3b2fd76f5f7cc5d4e43575f4c3642378b8874) | [三项记录](uvm-evidence/apb.log)中 full 与 smoke 的读事务随机化失败。random 虽然报告通过，实测仅 2000 笔写入且全部收到错误响应。 |
| [流接口帧校验](https://github.com/jtrejoss/axis-fcs-uvm/tree/69b5977b1b0a804724947e4215ee8bb40d63b205) | [展开记录](uvm-evidence/fcs.log)明确提示工具不支持 default disable iff。未关闭相关检查。 |

PRBS 项目的[验证计划](https://github.com/Mahendr99ar/prbs-serdes-uvm/blob/c2804774b5008e1872229f282e73d00ba458c036/docs/verification_plan.md)要求合并后的三个功能覆盖组达到 100%。[监视器](https://github.com/Mahendr99ar/prbs-serdes-uvm/blob/c2804774b5008e1872229f282e73d00ba458c036/tb/uvm/prbs_monitor.svh#L37-L42)为 many 设定 11 及以上的范围，XSim 2023.2 将其转换为 [11:0] 并发出警告。干净链路所有错误数为 0，按三项等权平均应为 (1 + 1/3 + 3/9) / 3 ≈ 55.6%，工具却给出 77.8%。因此不依据这批数据确认覆盖验收。本机另试 ModelSim SE 2020.4 的 UVM 1.2 编译，vsim 未取得运行许可，没有得到第二套实测证据。
