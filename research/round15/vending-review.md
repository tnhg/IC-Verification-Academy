# 按键、投币、余额与十进制显示工程复核

北京时间 2026 年 12 月 30 日。本轮从熟悉的自动售货机入手，把输入同步和去抖、比较边界、库存 RAM 及找零有效性放在一次交易中观察。

## 检索和筛选

- [GitHub 连接器查询](vending-search.json) 含 31 个查询，各取前 30 项，共 115 条命中，按 owner/repo 忽略大小写去重后 102 个名称。方向包括自动售货机、正交编码器、二进制转十进制、按钮和七段显示。另通过网页搜索发现 [VisVegetal/Vending-Machine](https://github.com/VisVegetal/Vending-Machine)。
- [快照](vending-snapshots.json) 保存 58 份 GitHub 默认分支 ZIP 的提交、归档摘要、文件数和根目录许可线索。初筛识别 39 份 MIT、11 份 Apache-2.0、8 份未识别。结合 RTL、仿真入口和自检判断进一步看代码，只有入选项目复取固定版并完整仿真。
- [其他平台记录](vending-other-platforms.json)中 GitLab API 六个查询获得 9 个名称，进一步查五份项目许可、提交和文件树。查询最多取前 50 项，每份文件树取前 100 项，达到上限的文件树已标注。Gitee 五次查询返回空数组。Codeberg 请求返回 HTTP 429，未列入空命中。

## 入选与实测

[固定提交](https://github.com/VisVegetal/Vending-Machine/tree/42d8df2d908f43f61eb25f438023372c5e2834cf) 的 ZIP 与默认分支 ZIP 去掉顶层目录后 12 份文件完全相同。上游 [README](../../labs/vending/vendor/vending/README.md) 和 [LICENSE](../../labs/vending/vendor/vending/LICENSE) 都明确 MIT 许可。原版权行只标注年份，未另列作者姓名，保持原文并标注仓库来源。见 [来源清单](../../labs/vending/source.json)。

1. 审查 [Makefile](../../labs/vending/vendor/vending/Makefile)、[原始测试台](../../labs/vending/vendor/vending/sim/tb_vending_machine.v)、[控制器](../../labs/vending/vendor/vending/src/main_controller.v)、[按键处理](../../labs/vending/vendor/vending/src/debouncer.v)、库存、价格和数据路径。使用隔离临时目录执行 make sim、make lint、make clean。原始测试台即使失败也可能正常结束，因此除退出码外逐项核对全部 56 个编号和成功尾行。[原始波形](../../labs/vending/logs/upstream.vcd.txt) 单独保留，重跑对照除日期外的全部内容。GTKWave 是可选界面，未启动。
2. 原始测试台部分操作紧邻上升沿，跨模拟器可能存在调度差异。平台同步探针从下降沿驱动，输出于上升沿后 1 ns 检查。[正例](../../labs/vending/logs/vending.log) 另有六组独立探针。验证 65,536 个金额的显示和退币、三种计数器宽度各 4,096 种按键历史、连续 128 次商品确认及一次 26 拍恰付交易。明细见 [sales.txt](../../labs/vending/logs/sales.txt)。
3. 只在临时副本将余额不足的两个比较条件从严格小于改为小于等于。第 21 拍误报不足，第 22 拍缺失出货，见 [故障日志](../../labs/vending/logs/vending.fault.log)。Windows 和 WSL 离线审计通过，另测试 22 份错误日志及 6 份损坏的结果文件，均被拒绝。
4. 余额饱和、库存初始化、确认前商品选择稳定和按键顺序操作等限定写入 [实验说明](../../labs/vending/README.md)。实际显示输出到 BCD 数码为止，未声称仿真七段扫描或机械执行机构。

## 其他候选的筛选结论

- [AkshitIIT-Ropar/Vending-Machine-FSM](https://github.com/AkshitIIT-Ropar/Vending-Machine-FSM/tree/c0eace252fc6ce3788323acb8df2e36a372dfe3a) 的运行脚本按 sim、src、tb 分目录寻找文件。固定候选归档的源文件和脚本全部位于根目录，目录与命令不一致，未改写脚本尝试准入。
- [Adrofier/Vending-Machine-Controller-using-Verilog](https://github.com/Adrofier/Vending-Machine-Controller-using-Verilog/tree/ccc669a249e0b5c0be0d662c830a068c1cdef23c) 的测试台只施加简单激励，缺少明确的自检和结束条件。[Bhavika612/Vending_Machine](https://github.com/Bhavika612/Vending_Machine/tree/491be9e9eeca0994d805b44d55a6067deb7491a3) 未随归档提供完整测试台。
- GitLab 的 [alaattinyilmaz/vending-machine](https://gitlab.com/alaattinyilmaz/vending-machine)、[complex-vending-machine-verilog](https://gitlab.com/k-dot-space/hdl/complex-vending-machine-verilog) 和 [SainaDaneshmandjahromi/VendingMachine](https://gitlab.com/SainaDaneshmandjahromi/VendingMachine) 没有从此次许可元数据和树记录确认可分发许可。[vhdl-multiplier-and-double-dabble](https://gitlab.com/AlcarKerlomesy/vhdl-multiplier-and-double-dabble) 提供 MPL-2.0 线索，但没有确认完整的自检流程。以上为筛选判断，并非运行失败。
