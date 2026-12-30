# 第 21 轮 · 从单端口 RAM 读懂完整 UVM 环境

北京时间 2026 年 12 月 30 日，批次 round21。希望初学者能从顶层依次找到定序器、驱动器、监视器、记分板与结束条件，并通过反例核实环境没有空跑。

## 检索范围与口径

- [GitHub 检索](memuvm-search.json) 共 44 组，覆盖 UVM、常见模拟器、片上总线、存储器、外设和寄存器模型。每组至多 30 条，累计返回 335 个名称，按 owner/repo 忽略大小写去重得到 289 个。跨轮按全站规则去重，分叉与同名派生项目可能共享设计。
- [静态快照](memuvm-snapshots.json) 记录了 147 份 GitHub 默认分支 ZIP，合计 7207 个文件条目。对单个文件不超过 250000 字节、路径合法的源码及文档进行初筛。按根目录常见许可文件匹配到 123 份 MIT、22 份 Apache-2.0，另有 2 份未匹配。86 份可在文本中同时找到继承 UVM 驱动器、监视器、代理、环境、记分板和序列相关基类的迹象。这个数字只用来发现候选，包含注释、模板或名称前缀匹配的可能性。
- GitLab 成功 11 组，返回 6 个名称，去重后为 5 个。复核其中 4 个项目的提交、许可字段和源码树，每棵树最多取 100 项。另一次 GitLab 请求与 Codeberg 查询收到 429，Gitee 两次为 403，失败的查询单独留档。未将请求失败等同于零命中。
- 最终采用固定提交 ZIP。与默认分支 ZIP 的归档前缀不同，已对比 ZIP 注释中的提交及去前缀后的全部文件字节一致。只有入选仓库的来源与实际使用的依赖进入运行检查。

## 准入证据

1. [KhoaLe-IC/uvm_memory](https://github.com/KhoaLe-IC/uvm_memory/tree/1136d6a60fa5af10bf1f68e56295c76fc62ff179)，核对 [MIT 原文](../../labs/memuvm/vendor/memuvm/LICENSE)、[24 个文件及固定包摘要](../../labs/memuvm/source.json)。阅读规格、测试计划、RTL、UVM 包、顶层、Makefile、Shell 及导出脚本。运行脚本在项目内写编译产物和日志。依赖脚本单独克隆 UVM，按 README 允许的 UVM_HOME 选项改用相同提交的校验包，无需执行下载脚本或改写源码。
2. 原版运行 [总记录](../../labs/memuvm/logs/memuvm.log) 含脚本语法检查、导出文件复核、一次完整编译与三次仿真。种子 1、17、42 分别检查 77/61、66/72、67/71 笔写/读，三组均为 138 笔。UVM 的警告、错误和致命计数全零。原版上游报告为 Verilator 5.054，本地 5.052 结果吻合。保留了外部库 uvm_pkg 的一条时间单位编译提醒，限制见[项目说明](../../labs/memuvm/README.md)。
3. [独立探针](../../labs/memuvm/probe.sv) 直接连接原 DUT，检查 32768 个二值输入组合，每次预置 16 个不同字节后再逐格回读。另设短用例，将内部单元首错和端口首错分开。监视值不参与预期值计算。
4. [临时注错](../../labs/memuvm/logs/memuvm.fault.log) 复现上游验证说明中的复位误写。UVM 种子 1 先后捕获 RDATA、HOLD。上游脚本返回 1，GNU make 返回 2。独立探针第 7 拍观测到存储改变，第 9 拍错误读回，第 10 拍保持错误，返回 1。未提交修改后的第三方 RTL。
5. 首次自动审计把 UVM 的 REPORT/SERVER 汇总标题也当成参与汇总的信息，误判了正常与故障记录。根据原始报告改为单独核验标题、严格匹配其余行与计数。保留两轮原始诊断并重新完整编译、运行。两轮原始记录复核得到同一组关键事件。另模拟篡改、遗漏和返回码伪造等 25 组数据，均被拒绝。统计不包含未实际验证的 VCS 网页平台。

## 静态排除与保留线索

- GitLab 项目 gb-code/design-verification-projects/uvm-verification-of-single-port-ram、parzival3/uvm_example、DavSanchez/uvm-framework-4-way-cache-memory、k20057/axi4_full_dma_uvm 的许可字段均为空。本轮没有足够的再分发依据。
- GitHub 的 VisheshG1/APB-Protocol-Verification-using-UVM 与 Yashas2801/Grey_counter_verification_uvm 在 ZIP 中未检出文件名含 LICENSE 的条目。仓库查询的许可筛选不能替代核对原件。
- [Sindhugd6472/apb-uvm-ral](https://github.com/Sindhugd6472/apb-uvm-ral) 的默认仿真是普通 SV，Makefile 的 test 目标明确提示 RAL 需另行集成并退出 1。[ashishkommineni/ahb-lite-uvm-verification](https://github.com/ashishkommineni/ahb-lite-uvm-verification) 的 UVM 回归入口使用 xrun，Verilator 单独运行烟雾测试。本轮不将两类测试混同。
- [akira-nishiyama/simple_axi_uvm](https://github.com/akira-nishiyama/simple_axi_uvm) 主要提供可供集成的 AXI VIP。[hjsanjana/pcie-tlp-uvm-verif](https://github.com/hjsanjana/pcie-tlp-uvm-verif) 的完整端点、排序与变异框架适合作为后续深入审查对象，先保留线索。这些候选只做静态审查，没有给出仿真结论。
