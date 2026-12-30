# 同步队列与数据流项目复核

北京时间 2026 年 12 月 30 日。本轮重点是同拍读写许可、空满与回绕、同步复位、队首数据以及可单独定位的故障。

## 检索与初审

- [GitHub 连接器检索](fifo-search.json) 覆盖同步 FIFO、skid buffer、弹性缓存、直通、参数化深度、断言和自检等。24 次查询共 99 条命中，按 owner/repo 忽略大小写去重为 68 个名称。每次取至多 30 条。
- [归档和其他平台记录](fifo-snapshots.json) 保存 GitHub 上 34 个默认分支 ZIP 的提交号、摘要、文件数和许可线索。26 份识别出 MIT，5 份识别出 Apache-2.0，3 份未识别。初审检查文件组成、验证台、自检线索和可执行入口。只有入选工程完成固定版本复核与仿真。
- GitLab 公开项目接口 12 次查询返回 41 条命中，去重后 38 个名称。对 5 个项目追加核对许可元数据、提交号和文件树。Gitee 5 次查询的返回均为空数组。Codeberg 第一次请求返回 HTTP 429，未计入结果。查询和文件树均取首屏，不代表平台全部资源。

## 入选与实测

[sindhelohitaksh/sync-fifo-verilog](https://github.com/sindhelohitaksh/sync-fifo-verilog/tree/910320179f77c9fd10a5a360f47b815938b0eb7d) 采用 [MIT 许可](../../labs/syncfifo/vendor/syncfifo/LICENSE)，原仓库同时具备独立移位参考模型、四个故障开关、明确的十组自检和 CI。按提交号重新取源，与初审归档逐路径、逐字节核对一致。完整保留 13 个文件。两份 ZIP 顶层目录名不同，固定提交对应摘要以 [source.json](../../labs/syncfifo/source.json) 为准。

1. 审阅 [RTL](../../labs/syncfifo/vendor/syncfifo/rtl/sync_fifo.v)、[测试台](../../labs/syncfifo/vendor/syncfifo/tb/tb_sync_fifo.v)、[Makefile](../../labs/syncfifo/vendor/syncfifo/Makefile)、[上游 CI](../../labs/syncfifo/vendor/syncfifo/.github/workflows/test.yml) 和测试计划。走原版 `make test`、`make mutate`、`make lint`，Icarus 12.0 自检十组全过，四个预置故障都产生预期错误，Verilator 5.020 实际执行 lint，无跳过或告警。核对每个故障的完整子日志，避免只看外层命令退出码。
2. [Python 参考队列](../../labs/syncfifo/vectors.py) 使用本拍请求和沿前参考长度生成预期，[SV 检查器](../../labs/syncfifo/replay.sv) 每拍核对数据、占用、空和满。深度 2 检查七种固定操作的全部 16807 条五拍历史。深度 4 跨 8 种读指针、5 种占用、8 种控制，全部 [320 个实测组合](../../labs/syncfifo/logs/positions.txt) 与预期相符。深度 16 检查 8192 拍压力输入及初始化和收尾。
3. [定向探针](../../labs/syncfifo/timeline.sv) 完成 19 拍，包含空时只写、满时只读、正常并发、写指针回绕、读空后保持、带数据复位。单独以 `-DBUG_4` 编译，确认第 9 拍沿前相同，沿后四个槽位的字节也一样，但漏读 C3 时指针和占用不同。模拟器同拍报 QUEUE_MISMATCH，退出 1。见 [完整回归](../../labs/syncfifo/logs/syncfifo.log) 和 [独立负例](../../labs/syncfifo/logs/syncfifo.fault.log)。
4. 开发期间首个便携启动脚本有换行转义错误，在仿真前报 FileNotFoundError。修正平台启动脚本后，从干净的临时目录重新完整执行，未修改上游代码或判据。Windows 和 WSL 离线审计均通过。另用 15 份损坏日志和一份截短的位置矩阵检查拒收能力，均被拒绝。

正例计 14 组，含原仓库十组和平台四组。独立检查的数据宽度为 8，深度为 2、4、16。枚举限于指定操作及长度，位置矩阵也只覆盖声明的控制维度，不能外推为所有数据、深度或任意历史均正确。

## 其他候选

| 来源 | 初审判断 |
| --- | --- |
| [Nitishkumar-eng/Synchronous-FIFO](https://github.com/Nitishkumar-eng/Synchronous-FIFO) | MIT，测试入口指定深度 2、5、8，后续可用于对照非二次幂深度 |
| [Soumya-git17/Sync-FIFO-SVA-Coverage-UVM](https://github.com/Soumya-git17/Sync-FIFO-SVA-Coverage-UVM) | MIT，含断言和覆盖采集命令，可另行核对工具版本与 UVM 流程 |
| [bmartini/skid-buffer](https://github.com/bmartini/skid-buffer)、[felipx/pipeline_skid_buffer](https://github.com/felipx/pipeline_skid_buffer) | MIT，快照中未找到配套独立自检流程 |
| [matztron/qy_elastic_buffer](https://github.com/matztron/qy_elastic_buffer)、[messak-amine/synchronous-fifo-sv](https://github.com/messak-amine/synchronous-fifo-sv)、[shreekanthkapparagaon/parameterized-sync-fifo](https://github.com/shreekanthkapparagaon/parameterized-sync-fifo) | 快照中未识别出明确的根目录许可，暂不分发 |
| [hreysenbach-vhdl/open-source/synchronous-fifo](https://gitlab.com/hreysenbach-vhdl/open-source/synchronous-fifo) | CERN-OHL-W-2.0，文件树仅见许可、说明和 VHDL 设计 |
| [jcorrecher/fifo](https://gitlab.com/jcorrecher/fifo) | GPL-3.0，VHDL、GHDL 和子模块组成另一条验证流程，保留为备选 |
| [JaberDara/fifo_uvm_verification](https://gitlab.com/JaberDara/fifo_uvm_verification)、[gb-code/verification-of-synchronous-fifo](https://gitlab.com/gb-code/design-verification-projects/verification-of-synchronous-fifo)、[hoffma/fifo-vhdl](https://gitlab.com/hoffma/fifo-vhdl) | 文件树含验证材料，许可记录不足，暂不分发 |

其他候选保留出处供去重。未执行的工程不作仿真成败判断。
