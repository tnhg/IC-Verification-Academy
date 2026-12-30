# CreditBridge-DV 信用流控、包顺序与 UVM 记分板

[原版固定提交](https://github.com/meetbhadra701-cloud/creditbridge-dv/tree/c619dc283a9b6e49dae6d36e19552d06afe3a28b) · Apache-2.0 · [许可证](vendor/credit/LICENSE) · [行为规范](vendor/credit/docs/SPEC.md)

先读逐拍短测，再读独立的 UVM 复位日志，最后看失败分类。这个教学桥把带有效字节和包尾的输入按序送往一个简化信用链路。输入风格类似 AXI4-Stream。输出没有 ready，复位解除时，valid 为高即在时钟沿发出一笔。它不实现 PCIe、CXL 或完整 AXI 一致性环境。

## 环境和命令

在平台根目录运行。离线审计只需 Python 3，依赖同版平台的 `labs/apbscore/runtime.py`、该目录的 `packages.json` 与 `labs/nmea/packages.json`，不联网也不启动模拟器。

```text
python -B labs/credit/audit.py
```

首次准备仿真工具。已有上两项缓存时直接执行第三条。

```text
python labs/nmea/runtime.py
python labs/apbscore/runtime.py
python -B labs/credit/runtime.py
```

实测 Windows PowerShell + WSL Ubuntu-20.04 x86_64。Windows 入口使用此名称的 WSL 发行版。需要 Python 3、curl、Bash、GNU Make、autoconf、flex、bison、Perl、系统 G++、git、binutils、dpkg-deb、awk、sed、grep、timeout 等开发工具。源码工具构建时本机系统 G++ 9.4.0。使用私有目录和每次独立的 WSL /tmp 空间，提供充足内存与空闲盘，六任务并行编译。没有全局安装。

| 入口 | 实际运行 |
|---|---|
| `python labs/credit/run.py credit` | 原版 lint、test、regression，平台四组压力探针和短回放 |
| `python labs/credit/run.py credit --fault` | 仅在临时 RTL 上冻结满队列交换时的读指针，短测精确检出后才返回成功 |
| `python labs/credit/run.py credit --full` | 全部上游仿真、合并覆盖、两组变异和控制实验。另两条命令负责独立探针 |

完整 UVM 回归需编译 10 次 UVM 模型，耗时显著高于常规入口。运行不需要网络。CSS 或页面回放不影响源件及实测。首次下载的 ZIP、工具构建产物保存在 `.runs/packages`，产物不随项目分发。运行记录写入 `.runs`，不覆盖 `logs`。完整命令的中间日志和归档用固定文件名，请分开时间执行两次完整命令。

### 版本和独立取得方式

上游 [复现说明](vendor/credit/docs/REPRODUCIBILITY.md) 指定的两个版本都按提交下载并校验，见 [runtime.py](runtime.py)。

- [Verilator 5.052](https://github.com/verilator/verilator/tree/ea338be98e1e838d3518809ce8899f85a009963c) 的 ZIP 摘要为 `388d1183396e311dc161db9c7353ae181f345dcb12c8f81fa1107213b9bdba3e`。执行 autoconf 与 configure，在 src 构建 verilator_bin 和 verilator_coverage_bin_dbg。版本通过工具提供的 VERILATOR_SRC_VERSION 记录固定提交。保留 [构建日志](logs/build.log)。其中 GNU Make 子任务主动使用单任务模式，会提示重新设置 jobserver。
- [Verilator 适配的 Accellera UVM 2020.3.2](https://github.com/verilator/uvm/tree/1eab10a7995c7846dcad7305b995ddb265880433) 的 ZIP 摘要为 `31ada030b3e28197d18f9d0c764d03e17fc398589167181800beec7f63da27df`。保留 DPI 和 VPI 仿真，SV UVM 库按此版本从源码编译。项目运行在 ZIP 副本，原脚本 git rev-parse 的结果为 unavailable。平台另在 commands.log 记录实际 SHA 与校验摘要。
- GCC/G++ 10.5、Z3 4.13.3 和私有运行库来自 nmea、apbscore 固定摘要的 deb 缓存。PATH 优先使用私有构建的 5.052。apbscore 缓存的 5.048 包随依赖验证，实际模拟器版本还在每次执行前独立检查。生成 C++ 使用 C++20、协程、pthread 和 O0 编译优化设置以节约构建时间。
- 机器上未装这些包时，可在另一台已验证主机先取得两个基础缓存和本目录两个 ZIP，再复制到各自 `.runs/packages`，在本机重建模拟器。下载不到固定版本或字节不同都终止。

## 常规验收

[来源清单](source.json) 固定 54 份文件及整份 ZIP，包含隐藏文件、脚本、文档、RTL、断言、定向和 UVM 环境。只给临时副本的原始 .sh 文件执行权限。原版 `make test` 在深度 8 执行 12 个定向场景，`make regression` 复跑这 12 个，再各跑深度 1、3 的特定测试。按场景与深度去重，项目页计 14 项。断言及 RTL 的 `make lint` 也必须通过。保存四份完整 VCD 及原始输出到 [directed.zip](logs/directed.zip)，逐个核对波形 SHA。上游的多个 feasibility 小文件展示工具探索和预期报错示范，不属于其正式回归目标。

平台 [oracle.py](oracle.py) 以队列保存每个接收数据的 data、keep、last，以尚未归还的笔数独立计算可用额度。每组从复位开始遍历 4⁶ 种六拍源端意图和归还意图，若上一拍停顿便保持原请求，若无已消费额度便抑制多余归还。意图可能映射到相同的引脚序列。另测同拍即时归还和长时间环回、复位、排空。[probe.sv](probe.sv) 不访问 DUT 内部。额度 1 只有一位，范围检查天然恒真，会让 Verilator 报 CMPCONST。该组独立实例保留无额度不得发送、无债务且无发送不得归还的两项实质性断言，并逐拍核对精确额度。其余三组直接实例化上游即时断言。

| 队列深度 / 最大额度 | 拍数 | 接收 | 发出 | 复位丢弃 | 满队列交换 |
|---|---:|---:|---:|---:|---:|
| 3 / 2 | 45,074 | 20,836 | 17,794 | 3,042 | 4,874 |
| 1 / 1 | 45,068 | 14,566 | 11,350 | 3,216 | 8,498 |
| 5 / 8 | 45,090 | 21,108 | 18,906 | 2,202 | 4,781 |
| 8 / 8 | 45,096 | 21,207 | 18,909 | 2,298 | 4,728 |
| 合计 | 180,328 | 77,717 | 66,959 | 10,758 | 22,881 |

短测另有 20 拍，收 8 笔、发 7 笔、复位清空 1 笔。TRACE 在上升沿采样，AFTER 在沿后 1 个仿真时间单位读取稳定输出。level 是独立队列计数。out 在没有发送时置零，head 在链路无效时也置零。同步复位沿上的输入输出都被忽略。该仿真没有声明硬件时钟频率，报告的时间不能用于估计芯片性能。

- [正常](logs/credit.log) 第 7 拍归还时额度仍为 0，沿后变成 1，第 8 拍才发送 B1。满队列接收 C2，同时再归还一个已消费额度。正确的新队首为 B2，剩余额度保持 1。
- [平台故障](logs/credit.fault.log) 第 8 拍沿后变成 C2，第 9 拍沿上触发 BEAT_MISMATCH。全字、有效字节及包尾一起比对。负例要求仿真退出值 1 和确切的错误时刻、原因与终止位置，不接受超时或编译失败。

## 完整 UVM 验收与边界

[原始命令](logs/commands.log) 与 [完整判定](logs/credit.full.log) 分开保留。先跑原版 101 冒烟、202 单测及 202、1 到 10 的 11 个回归种子。再用同一模型独立执行原类，404 覆盖压力、710 中途复位、711 额度归还、712 目标覆盖、713 包长交叉、714 和 715 单拍停顿。上游只列出 712–715 范围，后三类映射按本平台安排，714、715 是同一定向模式的重复运行。额外重放随机 1、2，检查两者输入序列确实不同，每个种子的覆盖与本轮原版回归一致。

[coverage.csv](logs/coverage.csv) 每行是一个参与合并的数据库，列出测试名、种子、接收、发送、丢弃、待比、累计命中，以及 52 个桶各自的命中次数。19 份参与合并的数据库包括 1 份冒烟、11 份回归和 7 份目标运行。完整回归摘要中的 `6 targeted tests` 按测试名统计，`backpressure_one` 使用 714、715 两个种子，所以 6 项合计 7 份。202 单测和两个调试重放未重复计入。合并由 verilator_coverage 执行，另按桶逐项相加核对，未排除未命中桶。

- 冒烟后 18/52，随机结束 34/52，404 后 44/52，712 后 47/52，713 后 51/52，714 后 52/52。最后一个目标是 1 拍背压。功能覆盖 100%，行覆盖 28.7%（3,739/13,034），报告范围还含验证库。只针对 32 位数据、深度 8、额度 8 的 UVM 配置。未宣称代码覆盖闭合、形式证明、四态验证或商业仿真器复核。
- 本机 GCC 与 Z3 版本不同于作者报告。404 本机实测 37 发 37 收，作者记录 36 发 36 收。累计覆盖中间值也有差异。随机种子相同仍可能受工具版本影响，本平台按本机归档逐项核验。
- [复位日志](logs/uvm-reset.log) 中，t=45 接收 A0000002，t=55 复位清空它，因此接收 11、发送 10、待比为 0。SB_OUTPUT 中的 q 在 pop_front 之前打印。原版记分板直接在同一上升沿进程采样接口，未使用两条分析 FIFO 的到达顺序来比较数据。输出分析 FIFO 没有持续排空，输入分析 FIFO 在复位时排空，长时间压力运行需另外评估内存增长。上游记分板主要核对顺序和排空，本平台另补精确发送时序与额度模型。
- UVM 构建沿用原版 -Wno-fatal。每次 306 条位宽诊断，156 条扩展、150 条截断，逐条标题用摘要锁定。三项断言和一次覆盖采样将 4 位无符号额度扩为 32 位，0 至 8 可准确表示。其余 302 条来自两个事务类的 uvm_field_int 自动化宏，涉及通用打包、比较参数和标志掩码。这些辅助方法未获全面独立验证。当前比较路径直接核对固定宽度的引脚字段。原版正常 UVM 仿真必须同时满足 UVM_WARNING、UVM_ERROR、UVM_FATAL 为 0、活动量匹配、检查排空和仿真正常结束。
- 上游五种变异在定向和 UVM 两处各检出一次。信用扣减与归还错误触发 SVA，仿真以 1 退出。顺序、包尾、复位指针错误的 UVM 进程都退出 0，但分别报告 75、16、8 个 SB_MISMATCH。另查干净原件负控制、故意传入不存在的测试名，后者虽退出 0 却有 INVTST，应归入环境错误。不能把退出值、失败字样或超时当成检出依据。
- [upstream.zip](logs/upstream.zip) 保存原版全部控制台记录、构建状态、仿真输出、变异源码、清单、覆盖报告、merged.dat 及各库功能桶原始行和摘要。另存 [databases.tar.xz](logs/databases.tar.xz) 中 27 份原始逐次数据库，包含重复、控制和未提前中止的变异运行。审核时只读取内容，不解压到磁盘。两次 SVA 终止没有完整覆盖库，也没有纳入合并。工具构建、依赖来源及所有归档摘要保留在项目内。
