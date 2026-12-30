# 双路路由器检索与复核

检索日为北京时间 2026 年 12 月 30 日。目标是用小型独立工程演示受约束激励、仲裁、跨拍保持与成交边界。

- [GitHub 检索清单](router-search.json) 保存 17 条查询，34 条命中记录，按忽略大小写的 owner/repo 去重后有 31 个名称。
- [快照和 GitLab 记录](router-snapshots.json) 包含 14 个 GitHub 默认分支 ZIP 的提交、归档 SHA-256、文件数和根目录许可线索。GitLab 公开项目查询 13 次，42 条命中记录，去重后 40 个命名空间，另核查 4 个具体项目的提交与文件树。搜索范围包含软件项目，命中数只描述候选来源。
- 只将通过审查的工程放进实验目录。其余仓库只保留名称、摘要或评审理由。未执行的候选没有仿真通过或失败结论。

## 入选依据

[avkcode/verilator-k8s 固定提交](https://github.com/avkcode/verilator-k8s/tree/cd387daa832be20d74dd8b98b861c3ede8ebf7e9) 包含 2×2 单拍包路由器、C++ 随机激励与按目的端口维护的记分板、Verilator 构建目标。两个出口分别有单独的暂停信号。可以给同一批请求施加不同限制，分开观察新包被接收与旧包被送出的时刻。

1. 默认分支 ZIP 的注释给出提交号。重新按该提交取回固定 ZIP，核对提交、文件集合与所有内容逐字节一致。两种归档的顶层目录名不同，可各自核对摘要。12 个文件原样保留，许可为 Apache-2.0。见 [来源清单](../../labs/router2/source.json) 与 [完整许可](../../labs/router2/vendor/router2/LICENSE)。
2. 阅读 RTL、C++、Makefile、README 和部署配置。只执行原有本地仿真目标 `make -C sim run`。默认种子 1、示例 1234 以及部署配置的索引种子 1000、1001、1002、1003 分别运行。5 个公开示例的接收、交付和阻塞数均逐项匹配。6 次实测共接收并交付 10,665 包，入口阻塞合计 8,734 次。未执行容器推送或部署，也未验证集群本身。
3. 上游按每个出口已接收的事务排空，随机阶段结束时收回仍未获准的请求。追加的 Python 模型会维持未完成请求，按每拍外部输入预测接收、完成与下一拍的输出。正常组 3 项独立探针覆盖 324 种端口控制组合，验证 2,048 拍受约束随机激励、16 拍固定优先争用、双出口带包复位和 12 个定向采样点。独立压力组接收 1,291 包，其中交付 1,289 包，复位清空 2 包。
4. 在临时副本中将任一出口就绪误当作两个出口都就绪。tick=3 错误授权，tick=4 上升沿之前的保持检查发现 A001 被 B001 覆盖，探针以指定故障终止。正常与故障记录见 [正常仿真](../../labs/router2/logs/router2.log) 和 [负例](../../labs/router2/logs/router2.fault.log)。
5. 平台自编探针的初版遇到 Verilator 位宽警告和向量测试第 13 行的控制值不一致。将非零测试写成显式比较，先把向量读进中间字段再对 DUT 输入赋值。完整重跑通过，未修改上游代码或关掉警告。对 10 份故意破坏的记录执行语义检查，漏跑、错种子、改数据、伪造后续拍及错误退出等均被拒绝。

通过数按 6 个原始种子加 3 项独立正例计。负例只衡量能否抓住指定错误。范围限默认 16 位宽、二态仿真和有界序列，不提供无饥饿证明，亦未把 324 种控制组合折算成代码覆盖率。

## 其他候选的静态结论

| 来源 | 本轮判定 |
|---|---|
| [yasnakateb/NoCRouter](https://github.com/yasnakateb/NoCRouter) | 未找到明确可再分发的根目录许可证 |
| [MasterPlayer/axi_memory_writer_pkt_intr](https://github.com/MasterPlayer/axi_memory_writer_pkt_intr)、[Roiasr/SmartNIC_Packet_Filter](https://github.com/Roiasr/SmartNIC_Packet_Filter) | 快照有 RTL，未找到配套自检测试台 |
| [rayyanrashid02/axi-packet-mover](https://github.com/rayyanrashid02/axi-packet-mover) | 有 FIFO 和 skid buffer 的测试台，未见包搬运顶层及端到端测试 |
| [MaduDayal/4x4-Packet-Router-Verification](https://github.com/MaduDayal/4x4-Packet-Router-Verification)、[Therockstar2001/Packet-Router-Qos-Scheduler](https://github.com/Therockstar2001/Packet-Router-Qos-Scheduler) | 前者 README 的流程使用 EDA Playground 和 VCS，后者 run.sh 写入预置 Riviera-PRO 环境。未在当前本地工具链运行 |
| [YoussefElzainy/Multi-Port-Packet-Router](https://github.com/YoussefElzainy/Multi-Port-Packet-Router) | 顶层三个写读场景通过打印传递成败，末尾为 $stop。当前选用带队列对账和随机背压的独立工程 |
| [sinjinigupta01/axis-qos-router](https://github.com/sinjinigupta01/axis-qos-router)、[sinjinigupta01/dv-regression-framework](https://github.com/sinjinigupta01/dv-regression-framework) | 保留进阶复核。前者包含四口 QoS、UVM、绑定检查器和变异测试，后者是多设计验证框架 |
| [sthornington/gemmm2s](https://github.com/sthornington/gemmm2s) | 有 C++ 测试与多个形式验证目标，可另作 DMA 和形式验证练习，暂未执行 |
| [Tomer-Harari/lora-telemetry-link](https://github.com/Tomer-Harari/lora-telemetry-link)、[Tomer-Harari/vita49.2-core](https://github.com/Tomer-Harari/vita49.2-core) | 包含系统建模和通信协议知识，保留后续学习帧格式时复核 |
| [vrctsssundaram/run-length-trace-compressor](https://github.com/vrctsssundaram/run-length-trace-compressor) | 自检及综合目标清楚，1 至 255 的计数边界和包尾值得单独实跑。此时待复核，后续[实跑记录](../../labs/rle/README.md)已补充 |
| [GitLab SKA 包生成器](https://gitlab.com/ska-telescope/ska-mid-talondx/firmware/spfrx/ska-mid-spfrx-packetizer) | 元数据标明 BSD-3-Clause。文件树有 VHDL、寄存器生成与 Stratix 10 IP 配置，完整依赖另查 |
| [GitLab JackBauer007/packet-router](https://gitlab.com/JackBauer007/packet-router)、[feddischson/msgdma-streamer](https://gitlab.com/feddischson/msgdma-streamer)、[detly/i2s_test](https://gitlab.com/detly/i2s_test) | 依次为 Java 项目、Qsys 与 Linux 驱动集成、I²S 的 C 示例。未发现本轮需要的独立 RTL 记分板工程 |
