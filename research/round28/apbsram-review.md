# APB 与 Wishbone 外设筛选记录

2026-12-30 使用 GitHub 仓库检索接口。[原词与顺序](apbsram-search.json) 包含 16 组查询，按每组第一页、上限 100 条记录，保留所有实际返回的 owner/repo 和 GitHub 仓库 ID。检索词请求 fork:false，不能据此保证所有非正式派生项目均被排除。

| 统计范围 | 数量 |
| --- | ---: |
| 16 组检索返回次数 | 603 |
| 将 owner/repo 转小写后去重 | 574 |
| 按 GitHub 仓库 ID 去重 | 574 |
| 第 27 轮检索与固定目录历史 | 3,648 |
| 另计历史直接选取的 5 个项目后 | 3,653 |
| 本次与历史并集重叠 | 135 |
| 本轮新增检索名 | 439 |
| 合并本组后的并集 | 4,092 |
| 进一步绑定提交、检查目录树 | 54 |

先用 `research/count.py` 的历史集合再并入当时已收录的 42 个项目。五个早期直接选取的名字为 alexforencich/verilog-i2c、alexforencich/verilog-lfsr、alexforencich/verilog-wishbone、Josedg45/pwm-verilog 和 nandland/spi-master。新检索不直接转化为入库数。

[固定目录证据](apbsram-trees.json) 从净增集合按名称、描述线索、语言、许可筛选条件挑选，优先有独立 DUT 和自检的入门级外设。先取默认分支最新提交，再按 commit.tree.sha 读取完整递归目录，54 个 SHA 和 54 个根树均各不相同。14 项在目录中没有找到许可文件。另有 1 项仅 RTL 子目录标有许可。遇到待核实的分发条件、工具依赖或过大范围均保留记录，不由此断言工程有缺陷。

四份进入进一步静态复核的快照同时核实仓库 ID、非 fork 标记及 MIT 许可。所需文本只从固定提交抓取，按字节数和 Git blob 编号逐件核对，未拉取波形截图。传感器监视器和 Wishbone UART 暂存为后备，仅查阅目录、说明和测试入口。以下两份进入本地实际运行。

## 选用 APB3 与 SRAM

[avanikumar/apb-uvm-verification 固定提交](https://github.com/avanikumar/apb-uvm-verification/tree/912776f10e228f856ac2572d1f51f7df73307798) 全树 12 个文件，根树 4e91b974582467bc7e9b7a3d8027c52e88b6a36a。仓库名称包含 UVM，此提交实际用 SystemVerilog 测试和逐拍参考模型，UVM 仍属计划。上游 README 的计划区落后于已提交的随机测试，示例通配符还带转义。复跑依据是同一提交的 [CI](https://github.com/avanikumar/apb-uvm-verification/blob/912776f10e228f856ac2572d1f51f7df73307798/.github/workflows/sim.yml)。测试源码和脚本完整保留。

原件用 Icarus 12 运行定向 1,163 项检查、200 个随机种子共 3,430,103 项检查。两套原生注错都报告检出 22 项。脚本可能把编译或超时当成检出，另用干净副本独立编译并执行全部故障，证实每项都有真实错值，首个随机种子已能触发全部 22 项。M 变体编译的组合块敏感列表提示保留在记录中，未把提示当成检测。另用 Python 重新生成所有种子的刺激事件与参考计数，正常启动 78,735 次，完成 77,862 次，忙时复位中断 873 次。详见 [项目复跑及边界](../../labs/apbsram/README.md)。

## 暂不选用 APB UVM 寄存器组

[Mahendr99ar/apb-regs-uvm 固定提交](https://github.com/Mahendr99ar/apb-regs-uvm/tree/30ef5bbd3fe3810c9da4642eed095239a77e5426) 使用 21 份文本，排除截图和预先生成的结果。上游 README 报告了 Vivado 2025.2，当前安装版本为 2023.2。以下结论限本机实际环境。日志合并标准输出与错误输出，统一换行，移除本机路径。源自不同入口的结果分开保留。

* 原版 [Verilator 5.052 静态检查](apbregs-lint.log) 和 [Icarus 12 定向测试](apbregs-directed.log) 通过。定向测试覆盖寄存器和链路，七次翻转的错误计数为 7。
* 原版 [Windows 入口](https://github.com/Mahendr99ar/apb-regs-uvm/blob/30ef5bbd3fe3810c9da4642eed095239a77e5426/sim/run_xsim.bat) 直接调用出现 Expected a switch but found r，未启动测试。[直接启动记录](apbregs-reg_func_test.log) 的外层命令退出 0。按说明先加载 settings64.bat 后仍出现同一症状，[复核记录](apbregs-windows.log) 的外层命令退出 1。两者均未见测试名确认或 UVM 报告。
* [原始工程创建 Tcl](https://github.com/Mahendr99ar/apb-regs-uvm/blob/30ef5bbd3fe3810c9da4642eed095239a77e5426/sim/create_vivado_project.tcl) 用 Vivado 批处理加载并执行工程模式的默认行为仿真，[reg_func_test 通过](apbregs-project.log)。
* [额外适配测试](apbregs-full.log) 在 Git Bash 调用原始 run_xsim.sh all，通过外部函数把 `-testplusarg UVM_TESTNAME=...` 原样放入 XSim 的 `-f` 参数文件。四个测试分别报告 54.2%、59.7%、94.4%、87.5%，均与上游 README 对应值一致。该适配没有改 RTL 或验证代码，也没有证明 Windows 原始入口可用。因此该项目暂留作“退出码与真实执行”复核样本。
