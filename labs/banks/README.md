# 四个客户端怎样共享四个存储分区

[固定提交 e5c56d4](https://github.com/OmPrajapati2110/sram-arbiter-uvm/tree/e5c56d438ece163236cf3108da25618bf9890b82) · [MIT](vendor/banks/LICENSE) · [56 个原文件及 SHA-256](source.json) · [规格](vendor/banks/docs/spec.md) · [验证计划](vendor/banks/docs/verification_plan.md)

上游用 SystemVerilog 编写硬件与断言，用 Python 的 pyuvm 组织验证组件，通过 cocotb 连接 Verilator。刚完成单端口 RAM 课时，建议先在第 1–4 拍找出谁能发请求，再看第 5–9 拍谁能取走响应。两个通道各有一对 valid 和 ready。

## 从一笔请求开始读

1. [顶层 RTL](vendor/banks/rtl/scratchpad_top.sv) 第 66–76 行判断客户端有没有空的响应槽。每个客户端最多一笔未交付响应。旧响应本拍将被取走时，允许同时送出新请求。
2. 每个分区有一套[轮询仲裁器](vendor/banks/rtl/rr_arbiter.sv)。按上次赢家的下一个编号开始查找，每拍每区最多给一路。第 1 拍四路写不同分区，第 2 拍三路争分区 0，给 C1，分区 3 同时给 C3。四位掩码按 C3、C2、C1、C0 排列。
3. [响应槽](vendor/banks/rtl/resp_slot.sv) 第 36–61 行处理已返回却尚未取走的数据。第 5 至 7 拍，C0 必须保持 A0，即使同一分区给 C1 返回了 E4。第 8 拍可以一边取走 A0，一边发送对地址 01 的读请求。第 9 拍才得到 B1。
4. [环境](vendor/banks/tb/env/env.py) 逐客户端建立代理。一个[监视器](vendor/banks/tb/env/monitor.py)观察全部端口，同一份快照送给[记分板](vendor/banks/tb/env/scoreboard.py)和[覆盖收集器](vendor/banks/tb/env/cov_collector.py)。这样才能知道同一分区当时有哪些竞争者。只看成功的请求会漏掉从未获准的一路。
5. [上游 T3](vendor/banks/tb/test_scratchpad.py) 把四个客户端送到同一分区，要求首次写入依次发生，随后读回。看 [T3 实测](logs/T3.log) 的 4 写、4 读、8 响应和 4 次读值比对。它与上面第 1 拍并行写的教学激励分别运行。

## 复现

在平台根目录执行。仅做归档复查时，Python 3.8 及以上版本即可，使用标准库，无需联网或启动仿真器。

```powershell
python -B labs/banks/audit.py
```

本机使用 Windows PowerShell、WSL Ubuntu-20.04 x86-64 和私有工具缓存。首次联网准备按下列顺序运行。缓存已完整时跳过。直接在同等 Linux 下运行，首行使用 `bash labs/newrtl/setup.sh`。需要 Bash、Python 3、GNU Make、curl、tar、dpkg-deb、Perl、G++、autoconf、flex、bison、binutils、git、awk、sed、grep 和 zlib 开发文件。给 WSL 的 /tmp 预留数 GiB 可用空间和并行编译所需内存。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/nmea/runtime.py
python labs/apbscore/runtime.py
python -B labs/credit/runtime.py
python labs/apbtimer/extras.py
python labs/mesi/runtime.py
python labs/banks/runtime.py
```

| 命令 | 实际执行 |
|---|---|
| `python labs/banks/run.py banks` | 原版 `make lint` 与 `make smoke J=4`，然后独立仿真 5,266 拍 |
| `python labs/banks/run.py banks --fault` | 原版 T4 单项注错，另运行带同一宏的独立探针。两项都在预定位置报错才返回成功 |
| `python labs/banks/run.py banks --full` | 原版 lint、单测、1,520 组矩阵、全部变异、代码覆盖、FST 波形、统计图、形式验证与综合。耗时明显长于日常入口 |

每次在 WSL /tmp 创建新目录，结束后删除自己的临时文件。封装仅复制需要运行的上游文件，在临时副本恢复两个 shell 文件的执行权限，不复用上游历史结果、统计图或编译产物。`logs/` 是只读的归档证据，重跑只覆盖 `.runs/` 下同名结果。运行时不安装系统依赖。不要把同一种模式同时运行两次。

- [工具加载](runtime.py) 复用 credit 的 Verilator 5.052、G++ 10 和 apbscore 的 Z3 4.13.3。credit 附带的 Accellera 库没有参与本项目 pyuvm 仿真。Python 使用 newrtl 的 CPython 3.11.13 与 find-libpython 0.5.0。cocotb 2.1.0 二进制扩展的启动横幅显示 3.11.14，[实测](logs/python-version.log)记录了解释器的 -VV 和扩展内对应版本、头文件路径的字符串。两处均保留。
- [仿真 wheel](packages.json) 固定 pyuvm 5.0.0、cocotb 2.1.0 及依赖。[作图 wheel](plot.json) 固定 matplotlib 3.10.7 及依赖。只在完整模式中加载作图包和 Ubuntu 20.04 的 liblz4-dev。首次生成 FST 时因缺少 lz4.h 而编译失败，改用私有解包的头文件和库后重新运行。
- 形式验证使用 mesi 和 apbtimer 的 SymbiYosys 0.52、Yosys 0.52、ABC 与 Z3。单独的 `make synth` 使用 Debian Yosys 0.23-6 与上述 ABC。0.52 将上游脚本中 ABC 门类型之间的逗号解析成命令分隔符，报错 `No such command: NAND`。0.23 能直接执行上游原命令。不同版本的通用门数与逻辑深度可能不同，不能据此推断芯片频率。
- 上游 CI 使用 Python 3.12 与 OSS CAD Suite。本地运行相同测试入口和原源码，固定为以上可用工具。上游 `sequences.py:47` 向 Combine 传入 Task 会触发弃用提示。当前版本仍支持这一调用，保留原始提示，未承诺新版兼容。上游仿真编译选项允许部分告警类别，另单独运行 `make lint` 的默认顶层检查。

## 数量怎样计算

[冒烟报告](logs/smoke.md) 共 15 项，配置 4×4 线性运行全部 13 个测试，配置 2×2 XOR 运行 T10、T12，各用种子 1。两组的自定义功能箱分别命中 62/62 和 27/29。后者缺少同地址下一拍先读后写、复位带待交付响应两项。平台项目通过数只记这 15 项。

[大矩阵](logs/full.md) 按配置、测试名及命令种子计数。它与冒烟集有交集，不能再把两组相加当成不同用例。T10 的命令种子 7 额外演示一次，T3 另开波形运行一次。这两次都已落在矩阵覆盖的组合里。

| 配置数量 | 每配置定向测试 | T10 种子 | T4、T6、T7、T11 各用种子 | 合计 |
|---|---:|---:|---:|---:|
| 7 组小配置 | 8 | 100 | 25 | 7 × 208 = 1,456 |
| 32×32 线性、XOR | 8 | 12 | 3 | 2 × 32 = 64 |

[逐项核对](checks.py) 检查 XML、日志、配置、时间、种子及每个功能箱的实际命中次数，拒收空跑、跳过和意外异常。9 个配置各自定义的功能箱在全量合并后均命中。上游 CoverageClosureTest 为定向补点。pyuvm 日志中的长整数是派生测试种子，与命令和 JUnit 的 seed 字段分开核对。

- 冒烟集记分板合计 6,150 笔请求、6,140 笔响应、1,749 次已知读比对。完整矩阵合计 1,652,787 笔请求、1,650,381 笔响应、559,811 次已知读比对。请求与响应的差额只发生在 T6 中途复位，受每客户端一份待交付响应的上限约束。按规格，复位清响应、计数器和轮询状态，保留已写的存储。
- [代码覆盖](logs/coverage.md) 仅限 4×4 线性，8 个定向测试，加上 5 个随机测试各 3 个种子。原脚本可在某一次仿真失败后继续合并，所以另查齐 23 份 XML、日志和单项覆盖数据。Verilator 5.052 统计行 30/30、分支 29/30、翻转 2,874/3,132、用户点 6/6。`scratchpad_top.sv:174` 接收数饱和分支未走到。上游留存的 5.054 统计口径与这里不同。
- [变异](logs/mutation.md) 针对 9 种问题各运行 6 个测试。54 次中有 41 次按预期检出，其余 13 次对相应变异不敏感。逐例确认具体测试和检查器，9 种变异均至少被一个测试捕获。
- [T12 实测](logs/study.md) 保留 32 个客户端的两种映射和 16 类工作负载。核对每个 CSV 的测量值、预测值和作图数据。只描述这组地址模式的周期数。
- [形式结果](logs/banks.full.log) 只覆盖轮询仲裁器。首次采样假定复位，复位解除后未获准的请求保持，advance 与有授权等价。检验互斥、请求资格、非空即工作和持续请求等待小于 N 拍。N=4、8 通过 k 归纳，N=16 由 ABC PDR 证明。N=4 在全请求条件下[分别到达四个赢家](logs/cover.log)，四个见证可以来自不同路径，不能视为同一条连续轮转波形。三种仲裁变异分别得到预期反例。形式模型没有覆盖整个存储系统，也没有证明下游会在有限时间内接收响应。

## 独立探针及负控

[Python 参考模型](oracle.py) 先计算出全部引脚向量与预期值，仿真开始后不再读 DUT 更新预期。模型只读写字地址和每个客户端的未交付响应。4 个分区分别用 4 个轮询起点和 16 种请求集合检查第一轮获准者，保持未获准请求直到接收。随后写遍 256 个地址、用固定种子 2204 施加 4,096 拍混合流量，排空、复位并回读所有地址。

[独立 SV 探针](probe.sv) 在上升沿前检查许可和响应，沿后 1 ns 检查三个计数器。时钟 10 ns。共 5,266 拍、8,121 次接收、8,120 次交付，另一次复位撤销尚未交付的响应。前 13 拍逐拍输出。只比对有效响应，未写地址不作为已知数据读取。这里是 Verilator 数字功能仿真，未验证四态 X/Z 传播、物理 SRAM、全部参数和全部流量组合。

两次[注错](logs/banks.fault.log)都用上游现成的 `BUG_READY_NO_STALL` 宏，原文件保持不变。

1. [T4，种子 1](logs/T4.fault.log) 在 60 ns 的只读阶段报告 CHK_ARB、CHK_SPUR，客户端是 C2。此时观察到给下一上升沿的稳定输入和组合输出。70 ns 时 AST_ONE_OUTSTANDING 检出同一问题。原运行器返回 1。
2. 独立探针没有绑定上游断言。第 5 拍即 55 ns 处，C0 的旧响应 A0 未被接收。期望许可 0010，实测 0011。探针在执行时钟上升沿之前触发 BANKS_SLOT 并返回 1，没有该拍沿后数据。两份轨迹的计时原点和激励不同。

`logs/banks.tar.xz`、`logs/banks.fault.tar.xz` 与 `logs/banks.full.tar.xz` 保存本地复跑的原始证据。完整归档含单项日志与 XML、功能覆盖、代码覆盖数据、FST、作图结果和形式验证日志与 VCD。离线审核不执行归档文件。
