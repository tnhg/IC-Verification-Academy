# 一笔单端口 RAM 请求怎样走完整套 UVM

[固定提交](https://github.com/KhoaLe-IC/uvm_memory/tree/1136d6a60fa5af10bf1f68e56295c76fc62ff179) · [MIT 许可](vendor/memuvm/LICENSE) · [24 个文件摘要](source.json) · [规格](vendor/memuvm/SPEC.md) · [测试计划](vendor/memuvm/TESTPLAN.md)

先看 [DUT](vendor/memuvm/rtl/sync_memory.sv) 的二十多行 RTL，再看 [顶层](vendor/memuvm/tb/top.sv) 如何连接虚接口，最后看 [UVM 组件](vendor/memuvm/tb/mem_pkg.sv) 如何分工。上游文档主要使用越南语。下文按原规格的 M01–M05 和测试场景 T01–T07 对应说明。

## 从双口 RAM 迁移

| 观察点 | 平台双口 RAM 课 | 这里的单端口 RAM |
|---|---|---|
| 同一拍 | 读写地址独立，可同时读和写 | 一套地址，最多一笔读或写 |
| 读时机 | 改动读地址后组合输出随之更新 | 在上升沿处理，等非阻塞赋值更新再采样 |
| 复位 | [该模块](../peripheral/vendor/ram/rtl/simple_dual_port_ram.sv) 没有复位输入 | rst_n 为低的上升沿忽略请求且清零读输出，存储内容保留 |
| 初始存储 | 先写已知值再比较 | 首次写入前没有规定读数，记分板用 known 标记 |

本项目固定为 16 格、每格 8 位。接口没有 ready 或 stall。M01 是同步复位。解除复位后，req=1 且 we=1 按 M02 写，we=0 按 M03 读。M04 规定 req=0 空闲。写和空闲都让 rvalid=0，同时保持此前的 rdata。M05 把未写先读排除在有效测试之外。不能把 Verilator 二值仿真中的初值视为真实上电保证。

## 运行

在平台根目录使用 Python 3.8 或更新版本。离线审计只读取本项目的原件、脚本与归档日志。

```text
python -B labs/memuvm/audit.py
```

实测环境为 Windows 上的 WSL Ubuntu-20.04 x86-64。仿真运行于 Linux 临时目录。需要 Bash、Python 3、curl、GNU Make、dpkg-deb，完整构建 Verilator 还需要 autoconf、flex、bison、Perl、C++ 编译器、binutils 等，见 [credit 工具说明](../credit/README.md)。首次准备联网并在平台私有目录缓存。已有相应缓存时可跳过前面的命令。直接使用 Linux 时第一条改为 bash labs/newrtl/setup.sh。

```text
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/nmea/runtime.py
python labs/apbscore/runtime.py
python -B labs/credit/runtime.py
python -B labs/memuvm/runtime.py
```

常规运行和故障复现都会从已校验源码重新编译。各自使用独立的 /tmp 目录，编译时四个作业并行。本机两次构建分别耗时约 54 和 53 秒，另需准备文件、仿真和核验的时间。当前结果写入 .runs，不改写 logs。相同模式的多次运行共享报告文件名，请顺序执行。

```text
python labs/memuvm/run.py memuvm
python labs/memuvm/run.py memuvm --fault
```

[运行依赖](runtime.py)核验旧项目的工具脚本，复用 GCC 10.5.0、Verilator 5.052 和 Icarus 12.0。另以精确长度及 SHA-256 校验 [CHIPS Alliance UVM](https://github.com/chipsalliance/uvm-verilator/tree/5d72b6618acfddece7f09382a032ccbc05862fdc) 与 Ubuntu 的 ripgrep 11.0.2，只解包到本次运行的目录。UVM 按上游 [setup_uvm.sh](vendor/memuvm/scripts/setup_uvm.sh) 的同一提交 5d72b66 配置 UVM_HOME，省去在线克隆。编译日志中的 chip/src/dpi/uvm_dpi.cc 和种子报告中的 chip/src/base 可核实具体库。工具预备记录中还有 credit 的共享 UVM 包，当前项目实际编译使用 CHIPS Alliance 版本。库自报 2020.3.2，保留原有的实现差异提示，详见该库 [DEVIATIONS.md](https://github.com/chipsalliance/uvm-verilator/blob/5d72b6618acfddece7f09382a032ccbc05862fdc/DEVIATIONS.md)。

## 原版实跑与判断依据

[完整命令与探针输出](logs/memuvm.log) 包含 make check、make export、make run SEED=1、make seed SEED=17、make seed SEED=42。导出文件与源库内随附的网页版文件逐字节一致。测试台、RTL、导出脚本和仿真脚本均未改。只验收上游的本地仿真流程，未使用 EDA Playground 或 VCS。

| 种子与原日志 | 写 | 读 | 复位期间上升沿 | 有效请求 |
|---|---:|---:|---:|---:|
| [1](logs/seed-1.log) | 77 | 61 | 5 | 138 |
| [17](logs/seed-17.log) | 66 | 72 | 5 | 138 |
| [42](logs/seed-42.log) | 67 | 71 | 5 | 138 |

统计口径为同一 mem_test 的 3 个种子。每次 16 写、16 读、4 次边界覆盖写及读、100 次伪随机操作、复位后两次读，共 138 笔。每次还有 1 次复位中写尝试，计入 writes_during_reset，排除在 checked_ops 之外。这些数字来自计数和约定场景，不能解释为原生 covergroup 覆盖率。

- [完整编译记录](logs/build.log) 中唯一的 TIMESCALEMOD 提醒来自外部库 uvm_pkg 缺少显式时标，DUT、mem_if 和 top 明确声明 1 ns / 1 ps。原脚本带 -Wno-fatal。外部库的时间单位声明不能被假定在其他模拟器上也完全相同。本机三种子的写读分布和故障值均与原作者 [5.054 结果](vendor/memuvm/results/VALIDATION.md) 相符。运行期 UVM_WARNING、UVM_ERROR、UVM_FATAL 分别为 0、0、0。
- 第 40–49 行的驱动器在下降沿放置请求，在上升沿通知序列 item_done。第 68–78 行监视器保存请求，延后 1 ps 读响应，再通过第 161 行建立的分析通道交给记分板。每个上升沿都送样本，包括空闲和复位。第 242、256 行使用 checked_ops 等待已经完成比较的有效请求数追上序列。
- 测试中的复位变化和驱动操作都安排在下降沿，监视器在上升沿读取控制字段。故障日志的两次采样都出现在对应时钟上升沿后 1 ps。此采样约定与当前接口匹配，其他设计应重新根据接口时序定义采样点。

## 独立复核与故障对照

[四态探针](probe.sv) 直接实例化同一份 RTL，不加载 UVM。每一组控制线 rst_n、req、we 的 8 种取值，与 16 个地址、256 个写数据组合交叉。每个目标输入前写 16 个互异且都不同于目标写数据的字节，施加一拍目标输入，再连续读回 16 格。独立参考数组只用输入建模，逐拍比较有效位和数据。共 32768 组输入，524288 次回读，加上初始复位共 1081345 拍。空闲和读操作中的写数据可能无关。这个枚举覆盖给定前置条件下的二值输入，未遍历全部存储状态、操作历史、参数或 X/Z 输入。

故障命令仅在临时副本的复位分支增加一次非法写，复现上游指定的自检场景。种子 1 选择 0x58 的逐位反码 0xA7。观察两套相互独立的记录。

1. [UVM 原平台](logs/seed-1.fault.log) 在 2785001 ps 报 RDATA，在 2795001 ps 报 HOLD。两条都期望 58，实测 A7。第一次读错以后，引脚仍是 A7，模型按应有值 58 更新 last_rdata。后一个错误不代表引脚又翻转了一次。上游运行脚本返回 1，make 返回 2。[故障编译](logs/build.fault.log) 与正常构建使用相同工具链。
2. [独立短测](logs/memuvm.fault.log) 从零另起时间轴。第 7 拍取内部单元 0 的值作诊断，误写发生时外部响应仍为零。第 9 拍首次读出错误，第 10 拍复核保持后停机，vvp 返回 1。正常短测继续至第 11 拍。内部单元值只打印，不参与独立预期计算。这段定向短测包含连续请求，不能当成原 UVM 随机激励的完整波形。
3. [脚本判定](checks.py) 校验版本、子进程退出码、精确的 UVM 错误类别、数量、时间、汇总、逐拍观测和停止边界。仅当两套检查都在指定位置检出故障时，故障命令才返回成功。源件和归档由 [证据摘要](evidence.json) 及 [离线审计](audit.py) 共同核对。
