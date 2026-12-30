# 曼彻斯特链路与串并转换项目复核

北京时间 2026 年 12 月 30 日。本轮聚焦半位的配对、编码违规与数据错误的区别、时钟使能和寄存器延迟。与已有串口接收项目的采样多数表决互补。

## 发现及筛选

- [GitHub 连接器检索](manchester-search.json) 共 25 个查询，涉及 PS/2、键盘接口、串并转换、曼彻斯特编解码等。每次至多取前 30 条，命中 134 条，忽略大小写按 owner/repo 去重后 119 个名称。
- [候选快照](manchester-snapshots.json) 记录 44 份 GitHub 默认分支归档的提交、文件数、ZIP 摘要和许可线索。初筛结果为 MIT 16 份、Apache-2.0 16 份、MulanPSL-2.0 两份、GPL-3.0 一份、未能识别九份。除入选版本外，许可线索仅用于筛选。对目标候选进一步审查实现、仿真入口、自检判据和依赖。没有对所有检索结果执行仿真。
- GitLab 两次成功查询获得 9 个名称，另两次查询及 Codeberg 查询均返回 HTTP 429，未把受限请求当做零命中。Gitee 五次查询返回空数组。未通过这些平台的名称记录推断许可或测试质量。

## 入选工程

[vishrutsharma777/manchester-encoding](https://github.com/vishrutsharma777/manchester-encoding/tree/303153ed639a060edf928f36cc238112378adfd7) 采用 [MIT 许可](../../labs/manchester/vendor/manchester/LICENSE)。再次按完整提交号取源，默认分支和固定提交的 ZIP 顶层目录名不同，内部相对路径和 20 份原件逐字节相同。见 [原件清单](../../labs/manchester/source.json)。

1. 审查 [链路顶层](../../labs/manchester/vendor/manchester/rtl/link_top.v)、编解码器、序列生成和检查器、[上游自检台](../../labs/manchester/vendor/manchester/tb/tb_link.v)、转储程序、[Python 脚本入口](../../labs/manchester/vendor/manchester/scripts/run_all.py)、[Makefile](../../labs/manchester/vendor/manchester/Makefile)、[Node 检查](../../labs/manchester/vendor/manchester/demo/check_model.js) 及 Pages 工作流。重点确认故障建模在测试台中，发送寄存器和接收使能的拍数一致。上游注释对某些跳变关系概括较宽，教学材料按实际 RTL 解释，仅要求同一符号内中点发生跳变。
2. 原脚本和 make all 在两份独立临时目录均通过。首次探索时，本地辅助程序将工具目录命名为 IV，影响 Makefile 的同名变量，导致命令未能启动。改用 IV_HOME 后重新执行两条完整路径，上游文件未修改。两个目录的实测序列和五档统计相同，重生成的 Markdown 表与固定版一致。两次都在有完整 RTL 输出的条件下再运行 Node 模型校验。详见 [正例日志](../../labs/manchester/logs/manchester.log)。
3. 原目录之外的四个自检探针覆盖 32 条单符号记录、4,096 种暂停序列、40 位数据窗内全部 3,241 组零至双位置翻转和 30 拍的回环。独立的 [Python 检查](../../labs/manchester/checks.py) 复算序列、符号、翻转表和逐拍记录。提前接收的临时故障在第 2 拍出现，监测器在第 5 拍报错并终止。见 [故障日志](../../labs/manchester/logs/manchester.fault.log)。离线拒收试验覆盖 20 份错误日志及 12 份错误结果文件。
4. 在隔离目录额外执行原版 make synth 和 make waves。Yosys 0.52 报告 540 个通用单元，波形目标通过自检并生成 296,997,949 字节 VCD，结果表仍一致。上述两项不计入默认回归，未分发大波形。未执行可选的 MATLAB 和外部 C MEX 跨仓库检查，未部署 Pages。验证边界及依赖见 [实验说明](../../labs/manchester/README.md)。

## 未入选示例

- [kitune-san/KFPS2IRKB](https://github.com/kitune-san/KFPS2IRKB/tree/5812164f5eb1112488ab4d4632fdec78f176af56) 的两份原脚本均在 Icarus 12.0 展开时失败。Test_KFPS2KB.sh 在 KFPS2KB_tb.sv 第 109 行遇到任务体内 return，退出码 1。Test_KFPS2IRKB.sh 在 KFPS2IRKB_tb.sv 第 134、145 行遇到同类错误，退出码 2。未跳过不兼容步骤，也未将其登记为可用项目。
- [alex-hatzi/TTO-PS2-Keyboard](https://github.com/alex-hatzi/TTO-PS2-Keyboard) 的模板测试仍检查加法，无法用于键盘帧签核。[AlnetharyT/ps2-interface](https://github.com/AlnetharyT/ps2-interface) 依赖 Questa 流程，本轮未在当前环境完成原样验证。
- [retroSoC/ps2](https://github.com/retroSoC/ps2) 的默认工具链涉及配套 Common、Verible、sv2v 等。[openecos-projects/apb4-ps2-keyboard-controller](https://github.com/openecos-projects/apb4-ps2-keyboard-controller) 原流程指向 VCS 与 Verdi。两者均未达到本轮可本机完整复跑的标准。
- 只有编码器或只留下波形、缺失许可声明或无法确认具备独立自检判据的项目均未收入。筛选结果仅适用于记录的版本、工具和本平台准入范围。
