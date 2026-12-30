# 分层 SystemVerilog 记分板与功能覆盖复核

北京时间 2026 年 12 月 30 日。目标是完整的约束随机、自检和回归流程，让学员能独立读懂一次失败，并复查合并覆盖率。

## 检索和筛选

- [GitHub 连接器](apbscore-search.json) 返回 25 个查询各自的前 30 项以内结果。219 条命中，仓库路径忽略大小写去重得 144 个。方向包括 SV 记分板、功能覆盖、UVM、SVA、APB 等。
- [来源记录](apbscore-snapshots.json) 含 55 份 GitHub 默认分支 ZIP 的提交号、文件数和 SHA-256。根目录许可文本初筛为 MIT 39 份、Apache-2.0 一份、未识别 15 份。只有最终选定工程重新按提交获取，并做完整的原版运行。
- [其他平台记录](apbscore-other-platforms.json)中，GitLab 六条检索返回 25 条记录、23 个不同仓库路径。额外复核五个候选的许可字段、提交与文件列表，每个树请求上限 100 项。Gitee 五条查询返回空数组，Codeberg 的请求收到 HTTP 429，单列不可用。

## 收录依据

[APB4 Register Bank](https://github.com/manasa-ashwathappa/apb4-regbank-verification/tree/2bf99df68f62bf9d1a99c9ada967e57b778ba2b3) 按提交获取完整 ZIP，去掉顶层目录后与默认分支快照的 29 个文件内容一致。[许可](../../labs/apbscore/vendor/apbscore/LICENSE) 为 MIT，作者 Manasa Ashwathappa。[逐文件固定摘要](../../labs/apbscore/source.json) 包含所有来源。上游 docs 的日志和图片另存于原件中，平台实测结果存于项目 logs。

1. 审查 [构建入口](../../labs/apbscore/vendor/apbscore/sim/Makefile)、[回归脚本](../../labs/apbscore/vendor/apbscore/sim/regress.sh)、RTL、事务对象、驱动、监视器、参考模型、功能覆盖和自检的调用关系。脚本在私有临时副本运行，编译和运行环境仅使用固定摘要的便携工具与系统基础命令。原版 Makefile 在 Verilator 5.032 报 Unknown warning specified: -Wno-COVERIGN。改用 5.048 后保留全部原始选项重跑，Z3 4.13.3 求解约束。未修改上游文本。
2. [运行日志](../../labs/apbscore/logs/apbscore.log) 记录五类测试各 10 个种子。50/50 通过，共 27,100 笔、132,664 次检查。考虑原 Makefile 的 tee 管道可能掩盖模拟器退出码，再直接启动 50 次对应二进制，核对每次退出码和报告正文。重复运行不另计通过数。只有 Verilator 分支使用的 31 个手工桶纳入覆盖率，未实跑商业工具的 covergroup。
3. 另跑上游两组注错，各固定种子 1、五类测试。BUG_STRB 有三次失败，BUG_W1C 有两次失败，均严格要求故障签名和数量，任何无关的断言错误都拒绝。三组按各自版本合并均命中 31 桶，见 [60 行明细](../../labs/apbscore/logs/coverage.csv)。
4. [独立模型](../../labs/apbscore/oracle.py) 遍历 4096 个地址的读写，逐个回读检查错误地址的写入别名，另遍历九个已映射地址的所有 16 个字节使能，检查事件优先级、计数回绕和复位。176,081 拍共 46,732 笔。短回放另有 13 笔，定向把慢读索引最低位反转后，第 8 拍沿后首现错误数据，第 9 拍成交时触发 [READ_MISMATCH](../../labs/apbscore/logs/apbscore.fault.log)。平台 Windows、WSL 离线审核通过，改坏 140 份日志或报表的测试均被拒绝。详见 [运行与限制](../../labs/apbscore/README.md)。

## 其他候选

- [hjsanjana/gpu-warp-scheduler-sva](https://github.com/hjsanjana/gpu-warp-scheduler-sva/tree/0cc258b6a7b9c5d87631b84e035d0107a190d4a8) 同时提供形式验证与仿真方向。此次优先选择能完整展现按拍观察、按事务检查、覆盖表合并及可控注错的项目，暂未验证其完整流程。
- [hjsanjana/axi4-xbar-uvm-deadlock](https://github.com/hjsanjana/axi4-xbar-uvm-deadlock/tree/ff45cb5f91e0992e9a5b0665cdc5808bb49668f5) 与 [iamavolk/UVM_3.1_Testbench](https://github.com/iamavolk/UVM_3.1_Testbench/tree/f6afd72589ca4fb7bcdc39d34edab8faf99dc748) 保留为 UVM 候选。本轮没有确认各自完整工具链与原始回归，不作已通过或实跑失败记录。
- GitLab 的 [APB_Protocol](https://gitlab.com/ahmed-ramsey-shahin/APB_Protocol)、[ai_apb_ral_design_verification](https://gitlab.com/Samarpana/ai_apb_ral_design_verification)、[uvm-training-apb-slave-verification](https://gitlab.com/milovan_puric/uvm-training-apb-slave-verification)、[fifo_uvm_verification](https://gitlab.com/JaberDara/fifo_uvm_verification) 均缺少可确认的许可字段。[UVM_FIFO_TB](https://gitlab.com/jayparmar717/UVM_FIFO_TB) 有 MIT 许可线索，但 FIFO 主题与现有项目重叠，未进一步验收。
