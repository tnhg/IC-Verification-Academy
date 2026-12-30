# 第 22 轮 · 从一套存储验证环境进到多端竞争

北京时间 2026 年 12 月 30 日。本轮寻找能训练同拍事务匹配、响应背压、功能覆盖与负控的完整工程。只推荐通过本地复现和独立审查的项目。

## 检索与计数

- [GitHub 查询清单](banks-search.json) 记录连接器返回的 72 组结果，每组最多取 30 条，累计 611 个名称。按 owner/repo 忽略大小写，本轮为 327 个。名称去重无法消除分叉之间的代码重合，也没有将它们全部当成独立验证项目。
- [快照清单](banks-snapshots.json) 的 GitHub 部分为 104 份可读取 ZIP，合计 6,242 个文件项。除 APB UART 子模块按父仓库记录的提交取包外，其余按默认分支 ZIP 注释记录完整提交号。单包限制 10,000,000 字节，ucf-draco-mike/vv-ds-01 超限未计入扫描。静态初筛只读路径合法、非链接且不超过 250,000 字节的文件。根目录常见许可文本匹配到 74 份 MIT、26 份 Apache-2.0、4 份未识别。脚本检索 RTL、验证目录、构建入口和检查调用，用于发现候选。只有进入深查的工程才阅读具体实现。
- GitLab 有 10 次成功查询，返回 5 个名称，去重后 5 个。对这 5 个复核了许可字段、提交和仓库树，每棵树至多 100 项。vborshch/cocotbext-spi、tymonx/pytest-cocotb-pyuvm 和 ohwr/project/epics-wb 的许可字段为空。另两个分别是 pyuvm 的 Debian 包和带课程资料的仓库，本轮未验证完整 DUT 回归。Codeberg 返回 HTTP 429，Gitee 返回 HTTP 403。失败查询单独记载，不算零命中。
- [最终来源](../../labs/banks/source.json) 单独固定到完整提交 ZIP。去除压缩包路径前缀后，对比默认分支与提交 ZIP 的全部文件字节相同。项目内的文档图、上游已有结果、CI 和许可都随 56 个文件原样保存。

## 入选项目与实测范围

[OmPrajapati2110/sram-arbiter-uvm](https://github.com/OmPrajapati2110/sram-arbiter-uvm/tree/e5c56d438ece163236cf3108da25618bf9890b82) · [MIT 原件](../../labs/banks/vendor/banks/LICENSE) · [项目说明](../../labs/banks/README.md)

1. 静态检查 [规格](../../labs/banks/vendor/banks/docs/spec.md)、[验证计划](../../labs/banks/vendor/banks/docs/verification_plan.md)、SystemVerilog RTL 与 SVA、pyuvm 激励、监视器、参考模型、记分板及覆盖收集器。检查 Makefile、仿真脚本、绘图及综合脚本、形式文件和 CI 的执行边界。形式脚本会清理各自的输出子目录，只在 WSL 私有临时副本中执行。新运行从空结果目录开始，原版 RTL、验证台和执行脚本保持字节一致。
2. [日常入口](../../labs/banks/logs/banks.log) 原版 lint 通过。原始冒烟集 4×4 线性 13 项、2×2 XOR 2 项，全部通过。完整矩阵覆盖这些组合，因此平台数字只计日常的 15 项。原版的 pyuvm 以 Python 实现验证组件，SVA 由 Verilator 运行。独立引脚检查使用同一 RTL，激励和期望由另一份 Python 模型预先计算，检查器由 SV 编写，不依靠上游的记分板得出结论。
3. [完整入口](../../labs/banks/logs/banks.full.log) 在 Verilator 5.052、cocotb 2.1.0、pyuvm 5.0.0 下从头通过。9 个配置、1,520 个配置/测试/种子组合。逐项核对 1,520 份 XML 与原始日志、功能覆盖原始数据及 9 份 T12 测量 CSV。各配置合并的自定义覆盖箱均命中。全量矩阵记分板计数为 1,652,787 次接收、1,650,381 次交付，差额只发生在 T6 中途复位。允许复位撤销未交付响应，限制为每客户端最多一份。
4. [代码覆盖](../../labs/banks/logs/coverage.md) 单独运行 4×4 线性 23 项，行 30/30，分支 29/30，翻转 2,874/3,132，自定义用户点 6/6。接收计数器饱和分支没有走到。保留原测中 Combine 接收 Task 的弃用警告。未覆盖 X/Z 传播、物理时序和任意参数。上游 `scripts/code_cov.py` 的合并操作和 `scripts/mutate.py` 的异常捕获都不能单独证明每项仿真真的做了有效检查。平台另行读取单项日志及 XML，拒收缺失、跳过和异常退出。
5. [仿真变异](../../labs/banks/logs/mutation.md) 为 9 种变异各跑 6 个测试。按预期的具体测试、检查器复核 41 次捕获，剩下的 13 次对相应变异不敏感。9 种变异都被捕获。轮询仲裁器单独完成 N=4、8 的 k 归纳证明、N=16 的 ABC PDR 证明、N=4 的四个全请求获准见证和三种变异的反例。首次复位、等待时请求保持、授权被消费是形式假设。四个覆盖见证分别达到各路获准，未据此宣称一条波形中完成了整轮服务，证明范围也不包含存储数据通路。
6. [独立探针](../../labs/banks/probe.sv) 在 4×4 线性配置对 4 个分区、4 个轮询起点、16 个请求集合逐组检查，另跑稳定背压混合流量和全地址回读。5,266 拍共 8,121 次接收，8,120 次交付，1 次复位取消。打开上游 BUG_READY_NO_STALL 后，[T4 原版](../../labs/banks/logs/T4.fault.log) 60 ns 发现 C2 的错误许可，70 ns 同一错误触发断言。[独立负例](../../labs/banks/logs/banks.fault.log) 在第 5 拍、55 ns、上升沿前检出 C0 错误获准，立即停止。原始进程各返回 1。两条时间轴分别标注，不拼接为同一个用例。
7. [离线检查](../../labs/banks/audit.py) 验证原始源码、脚本、归档和每项实际运行结果。将计数、种子、命令、XML、证据内容或断言时间改错，或删除部分记录，42 份负样本均被拒绝。[检查记录](banks-screen/gate.log)保留实际检测位置。

## 工具差异及恢复

- 第一次调用 Yosys 0.52 执行 `make synth` 时，它把逗号分隔的 ABC 门类型当作独立命令，报 NAND 不存在。[初始诊断及复测](banks-screen/synth-version.log)保留退出码及五组非空统计。私有 Debian Yosys 0.23-6 可以按原脚本运行，SBY 仍使用独立的 0.52。综合结果只描述当前工具的通用门，不能用于推断芯片时序。
- [FST 首次构建日志](banks-screen/fst-build.log)显示少了 lz4.h。按 Ubuntu Focal 的索引固定 liblz4-dev 1.9.2-2ubuntu0.20.04.1，在临时目录解包。重新构建的 make waves 实测 T3 通过且生成 FST。完整入口还重建了 [T12 图表数据](../../labs/banks/logs/study.md)。32×32 两种映射下，hot_bank 是按本模式的分区 0 重新选址，不能直接当作相同地址串进行性能比较。
- 初次封装误将探针的预期失败退出码写为 -6，实测此版 Verilator 在指定 BANKS_SLOT 诊断后返回 1。改为同时核验精确时间、端口、掩码、故障信息、停止位置和实际返回码，并重新执行正反用例。早期 Icarus 12 对动态 packed 下标不能完整展开，此项目只报告 Verilator 的实测结果。
- 同一上游矩阵在独立工作目录重复执行，最终通过证据以完整入口归档为准。固定的 CPython 命令行解释器报告 3.11.13，cocotb 二进制扩展的启动横幅显示 3.11.14。保留[版本核验片段](../../labs/banks/logs/python-version.log)，没有改写上游日志。

## 排除实录 A · 记分板通过，实际多写了一次

[smitarekar/axi4-crossbar](https://github.com/smitarekar/axi4-crossbar/tree/a50d55887dddfc4a7d24c1f9ed615fe8fc8c9243) 在 Icarus 12 上六个 testbench 和附加 APB 桥均通过。Verilator 5.052 运行五个 UVM 测试也报告零错误和零致命。可疑之处是两路各 50 次写却记为 51、50，另一个 smoke_test 的序列明确只做一次写、一次读，记分板却报 3 次通过。

复现使用上述固定提交、作为相邻目录的 [APB UART RTL](https://github.com/smitarekar/apb-uart/tree/5c06ac1208884d8ceedffd6cc5cc8e08a6964fc8)，以及 [uvm-core 固定依赖](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544)。临时 Git 配置把上游 setup_uvm.sh 里的 clone 地址映射到固定版本的本地仓库，保留脚本自带的 DPI 适配流程。

```bash
make -C sim sim
make -C sim bridge
make -C sim uvm TEST=contention_fairness_test
./sim/uvm_obj_dir/sim_uvm +UVM_TESTNAME=smoke_test
```

另取同版本新副本，把[只观察、不驱动的探针](banks-screen/xbar_tap.svh)内容放到 `tb/uvm/tb_top.sv` 的 endmodule 之前，运行 `make -C sim uvm TEST=smoke_test`。[日志节选](banks-screen/xbar-excerpt.log)显示 25、45 ns 时 M0 和 S0 都发生完全相同的写地址与写数据握手，35、55 ns 分别收到成功响应，65、75 ns 再完成一次读。该输出说明重复写已经到达从端。检查驱动器发现它提前判断 ready 后再等上升沿，复位在 20 ns 解除，可能漏记解除后第一拍。没有通过改驱动器验证修复，故只将这一点保留为原因线索。该快照不收录。

## 排除实录 B · 已完成的 APB 写受空闲数据影响

[smitarekar/apb-uart-verification](https://github.com/smitarekar/apb-uart-verification/tree/e37f7a2837e30f52277e759b2686ec67e760dcaa) 引用[子模块](https://github.com/smitarekar/apb-uart/tree/5c06ac1208884d8ceedffd6cc5cc8e08a6964fc8)。`apb_uart_top.v` 第 48、62 行将发送启动信号寄存了一拍，却把当前 PWDATA 直接接到发送器。`uart_tx.v` 第 39–40 行在收到启动指示时才装载数据。

将[独立探针](banks-screen/apb_gap.sv)放到子模块根目录，使用 Icarus 12 执行。两次写入参数完全相同，第二次仅在总线进入空闲后改变 PWDATA。

```bash
iverilog -g2012 -s apb_gap -o gap.vvp rtl/*.v apb_gap.sv
vvp gap.vvp +hold
vvp gap.vvp
```

[实测记录](banks-screen/apb-excerpt.log)中的时间按 ps 计。85 ns 接受 5A，90 ns 已撤回 PSEL。空闲保持原值时串行解码为 5A，空闲总线变成 C3 时却发出 C3。后者返回 1。该反例已经成立，没有继续跑上层 UVM，也没有收录。

## 其他静态筛查线索

- [MehanathanS/packet-router](https://github.com/MehanathanS/packet-router/blob/7beb0089295ac9a0dc96bbc93115110d4ed962a7/pytb/transaction.py) 在固定 FCS 类型的分支中检查 test_DA 是否等于 good。地址参数允许的只有 rand、valid、invalid，指定正确 FCS 时该分支无法按预期选中。仅做静态检查。
- [archana95in/gpu-mem-arbiter-uvm](https://github.com/archana95in/gpu-mem-arbiter-uvm/tree/fd84cb2505c6d5cdaa23a86c681bc8d513b151eb) 的 README 主动记录了持续竞争时两个客户端的份额超出目标容差，且原回归未固定随机种子。保留研究线索，不计作已通过工程。
