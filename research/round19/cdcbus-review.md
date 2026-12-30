# 第 19 轮 · 跨时钟事件与采样差异

北京时间 2026 年 12 月 30 日，批次 round19。课题选择四相请求与应答传输，补充已有的双时钟 FIFO 课程。重点区分发送端承诺、接收端看到请求、真实数据交付与下一笔允许发送的时刻。

## 检索范围与去重

- [GitHub 仓库检索](cdcbus-search.json) 有 32 组查询，各自最多取前 30 项。196 次命中，按 owner/repo 忽略大小写去重为 141 个名称。检索词涵盖时钟域交叉、双时钟、请求与应答、异步数据、串口、UVM 与自检。
- [版本快照和其他平台](cdcbus-snapshots.json) 保留 78 份 GitHub 默认分支 ZIP 的固定提交、归档 SHA-256、文件数和许可候选。根目录文本初筛 51 份 MIT、5 份 Apache-2.0、22 份未识别。该结果服务于筛选，只有入选工程逐项核过许可和全部源文件。单个上游 ShahdSherif146/Low-Power-Configurable-Multi-Clock-Digital-System-RTL-to-GDS 超过本次初筛 10 MB 上限，未读取完整 ZIP，不计入 78 份。
- GitLab 7 组查询共返回 4 个不同名称。其中 3 个相关工程加入固定提交与文件树核查。Gitee 5 组查询均无命中。Codeberg 返回 HTTP 429，单列为不可用。检索有结果数量上限，不能当作平台全部库存或系统性排名。跨轮去重沿用全站规范。
- GitHub 主分支 ZIP 与按提交 URL 获取的 ZIP 根路径不同，二进制摘要不可混用。确认入选工程两个归档的提交标记相同，逐文件内容完全相同。快照的 github 字段记录 HEAD 归档，admitted 字段和项目清单采用固定提交 ZIP。

## 入选依据

[SarahLakzit/cdc-toolkit 固定提交](https://github.com/SarahLakzit/cdc-toolkit/tree/76e466de9ced798251e98cc456a55c2b1005b24a) 采用 [MIT 许可](../../labs/cdcbus/vendor/cdcbus/LICENSE)。[清单](../../labs/cdcbus/source.json) 包含 13 个文件。检查了 Makefile、Python 驱动器、五份 RTL、测试台、文档和原有历史诊断。运行部分没有联网操作、第三方插件或主机命令扩展。所有可执行仿真命令都在临时目录完成。

1. [上游实际输出](../../labs/cdcbus/logs/upstream.log) 从完整源码执行 make test、make lint、make verilator 和 make icarus。5 项独立静态检查、2 项构建、12 项正例、4 项故障对照、2 项结果对照，合计 25/25。平台项目计数只含 12 项正例。各工具同配置在两套构建间交替重启 5 次，合计 280 次。固定工具结果一致。跨工具错误二进制 FIFO 各暴露 10 个种子，漏检集合不同。
2. [独立正例](../../labs/cdcbus/logs/cdcbus.log) 用无竞态的启动时序、外部握手计数和独立队列复核。44 组双时钟握手各遍历全部 256 个字节，48 组 FIFO 共收发各 12,288 笔。控制信号真实翻转 256 次，并明确构造 07 到 08 的位偏移。控制信号经过两级同步，数据另由握手协议保持。
3. [独立故障](../../labs/cdcbus/logs/cdcbus.fault.log) 只改临时 RTL 副本中的一次状态跳转。57 ns 上报 EARLY_IDLE，源端接着提前接收 B2，目的端 54 与 64 ns 的上升沿都看不到中间的低电平。84 ns 收到 DELIVERY 报错，检查器要求 vvp 真正退出 1。
4. 上游复位释放与序列初始化存在调度差异。额外检查使用独立程序并避开复位沿，固定配置重复与独立正例均通过。首次起草检查器时，把所有错误 FIFO 都要求出现 LOSS/DUP 与 PHANTOM 两类信息。逐项实查发现 Verilator 种子 2 在首 400 笔顺序正常，后续第 401 次才发生幽灵读。已按工具及种子核对真实错误类别和数量，未修改原版自检。另做 16 项日志篡改试验，漏行、改值、假退出及错配种子均被拒绝。原台告警与限制在 [工程说明](../../labs/cdcbus/README.md) 中列出。
5. 项目没有上板或模拟电路层面的验证。本次观测只能支持指定工具与配置下的数字功能结论。

## 未纳入本轮的候选

以下为文档和源文件筛查。未运行的项目不作失败判定。

| 候选 | 观察及处理 |
| --- | --- |
| [Tomer-Harari/cdc-verification-lib](https://github.com/Tomer-Harari/cdc-verification-lib) | 含电平、脉冲、握手与 FIFO，验证设计清楚。完整 CI 另需 SymbiYosys、Z3、特定工具套件与 cocotb 环境，本轮未做全流程验证，保留为后续形式验证候选。 |
| [moaz-kh/cdc_lib](https://github.com/moaz-kh/cdc_lib) | 有 10 个测试台，作者说明 iCE40 综合命令存在 include 搜索路径问题。优先选择双工具且能完整复核故障的候选。 |
| [NguyenDinhNhatNguyen/uvm-cdc-async](https://github.com/NguyenDinhNhatNguyen/uvm-cdc-async) | 原脚本针对 Questa，未在当前工具上验证全部 UVM 入口。 |
| [zhaoshengteh/FPGA-CDC-Verification](https://github.com/zhaoshengteh/FPGA-CDC-Verification) | all 还涵盖 pytest、cocotb 和两个形式验证任务，整套未执行。 |
| [ONNYbreh/cdc-handshake-uvm](https://github.com/ONNYbreh/cdc-handshake-uvm) | UVM 框架与握手内容相关，未确认可分发许可。 |
| [hoffma/dual-clock-fifo](https://gitlab.com/hoffma/dual-clock-fifo) | GitLab 报告 MIT，包含 VHDL、Makefile、测试台。主题与现有 FIFO 工程接近，保留候选。 |
| [Diyar.m/async_fifo](https://gitlab.com/Diyar.m/async_fifo)、[alikeramatipour/async_fifo](https://gitlab.com/alikeramatipour/async_fifo) | GitLab 未提供可确认的许可证信息，不入选。 |
