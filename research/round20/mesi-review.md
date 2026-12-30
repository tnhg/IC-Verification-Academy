# 第 20 轮 · 形式验证与缓存一致性

北京时间 2026 年 12 月 30 日，批次 round20。选题目标是初识 assume、assert、cover 的分工，使用真实归纳证明和可逐步回放的反例，补足仅靠定向仿真无法展示的验证过程。

## 检索范围

- [GitHub 查询](mesi-search.json) 35 组、191 次命中，按 owner/repo 忽略大小写去重后共 111 个名称。查询按工具、形式验证、仲裁、控制器、缓冲、总线、验证环境与硬件描述语言展开，每组最多 30 条结果。未展开与普通数字电路无关的命中。
- [固定快照与其他平台](mesi-snapshots.json) 中有 47 份 GitHub 默认分支 ZIP 的提交、文件数与 SHA-256。根许可文本初筛 41 项 MIT、6 项 Apache-2.0。36 份包含 .sby。只按仓库名去重，镜像、教学派生与同名分叉不能视为不同设计，跨轮沿用全站去重口径。
- GitLab 14 组查询返回 42 个不同名称。复核了 5 个项目的最新提交、许可字段和源码树。Gitee 两个成功查询均无结果，另一个返回 HTTP 403。Codeberg 返回 HTTP 429。失败的请求独立记录。检索无结果和平台没有对应项目是不同结论。
- 候选版本中的 GitHub HEAD 归档和入选工程的固定 SHA 归档不能直接比较 ZIP 摘要。两个 ZIP 的提交标记与全部文件内容已经逐一核对一致。最终采用提交指定的归档。

## 准入与复跑

1. [nimishadeepak10/mesi-cache-coherence-verification](https://github.com/nimishadeepak10/mesi-cache-coherence-verification/tree/2a06a8d2186392b827b8d814404fe2fa47224d5d) 固定为 2a06a8d2186392b827b8d814404fe2fa47224d5d。核对 [MIT 许可](../../labs/mesi/vendor/mesi/LICENSE)、[11 个文件摘要](../../labs/mesi/source.json)、三份 RTL、四份 SBY 配置和验证计划。SBY 脚本只读本地设计并生成模型，未调用外部下载或设备。完整源库无原生动态仿真测试台，原版验收入口均为形式任务。动态检查由平台独立添加。
2. 在 WSL Ubuntu-20.04 中使用 [私有工具脚本](../../labs/mesi/runtime.py)，保留原始 smtbmc 引擎。新依赖仅有同版 SymbiYosys、Click 及 Yices 发布包，Yosys 与 Icarus 复用平台已校验软件包。官方发布页的直接下载地址曾连接重置，改从同一官方资产 API 获取，字节数和 SHA-256 与上游公布值一致。临时目录里的工具不替换系统环境。
3. [原始形式记录](../../labs/mesi/logs/formal.log) 包含四个原版任务与一组单列的补充覆盖。证明部分逐个核对 0 至 19 步基础检查和成功的时间归纳。单缓存 1 条、三缓存 25 条断言中有 4 条编码范围检查在二值模型中恒真。覆盖部分实际命中 3 和 19 个实例，共 20 份 VCD。原 README 有一处摘要写 8 类，以 RTL C1 到 C9 与实际模型展开结果为准。
4. [独立检查](../../labs/mesi/logs/mesi.log) 对每个上游有效触发条件补充场景，附加 36 个具名覆盖全部命中。另从复位走到所有可达状态，枚举外部输入，独立审核 36 条单缓存和 141 条三缓存状态转移。A2 引用 DUT 自己的总线活动，仿真端则用参考状态和 CPU 读写条件约束，交叉核对总线输出。证明环境假设和二值限制见 [工程说明](../../labs/mesi/README.md)。
5. [负控](../../labs/mesi/logs/mesi.fault.log) 只在临时副本改变 M 状态接收到远端读时的下一状态。原证明由基础检查抓到 P2 和 P8，sby 返回 2。求解器第 3 步状态 IMS，第 4 步报告违例。独立 Icarus 在第 2 拍沿后观测到预期 ISS、实际 IMS，仿真返回 1。两轮完整复跑的事件序列、全部状态查询与导出的两份关键 VCD 一致。
6. [离线审核](../../labs/mesi/audit.py) 复算工具记录、SBY 有效输入、模型与假设、全部 VCD 见证及仿真结果。另对临时副本实施 23 个负向检查，覆盖归纳证据缺失、约束或覆盖被替换、错误状态、原始故障被隐藏及伪造退出码等，全部被拒绝。

## 留存候选

以下为筛选原因，未实跑的工程不标记为失败。

| 项目 | 取舍 |
| --- | --- |
| [luay-bh/fifo-arbiter-formal](https://github.com/luay-bh/fifo-arbiter-formal) | MIT，含 prove、cover、bug 工程和集中脚本。FIFO 和轮询仲裁已有独立课程，留作复习候选。 |
| [hjsanjana/gpu-warp-scheduler-sva](https://github.com/hjsanjana/gpu-warp-scheduler-sva) | MIT，有 LRR 与 GTO 两套策略、回归、形式和综合任务。留作后续公平性进阶候选，本轮未执行整套。 |
| [Talha-Dmr/spacewire-light-verification](https://github.com/Talha-Dmr/spacewire-light-verification) | DUT 另从外部镜像获取，原库自身缺少这部分源码，完整执行还依赖 GHDL 等工具。 |
| [JaiminKadiwal/verified-rtl-blocks](https://github.com/JaiminKadiwal/verified-rtl-blocks) | 有多种小电路，lint、Icarus、cocotb 和形式验证共同构成验收。已有多项同方向练习，暂未全流程验证。 |
| [GitLab MSI/MESI 仿真](https://gitlab.com/gb-code/sims/cache-mem-simulator-msi-mesi)、[双级缓存](https://gitlab.com/gabrielbarrantes/two-level-cache-simulator-mesi-protocol)、[层级缓存](https://gitlab.com/tgupta3/ECE-506-multivel-cache-coherence) | 树中以 C++ 程序为主，未确认再分发许可。 |
| [GitLab FIFO 验证](https://gitlab.com/gb-code/design-verification-projects/verification-of-synchronous-fifo)、[工具安装脚本](https://gitlab.com/devhdl/verilator-symbiyosys-install-script) | 前者许可未确认，后者为安装脚本，未运行。 |
