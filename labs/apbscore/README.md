# APB4 寄存器组的监视器、记分板与功能覆盖

[上游固定版本](https://github.com/manasa-ashwathappa/apb4-regbank-verification/tree/2bf99df68f62bf9d1a99c9ada967e57b778ba2b3) · MIT · Copyright (c) 2026 Manasa Ashwathappa

先在短回放里分清等待与成交，再读原始环境的 `tb/apb_monitor.sv`、`tb/scoreboard.sv`、`tb/coverage_model.sv`。监视器每拍把 `cycle_obs` 放进邮箱，只有成交才附加 `xfer`。记分板每拍比对 IRQ，成交时另查错误响应和读数据，最后更新模型。即使总线空闲，外设事件仍可改变状态。

## 复跑

从平台根目录执行。只看归档和离线审计时只需要 Python 3 及同版平台的 `labs/nmea/packages.json`。

```text
python -B labs/apbscore/audit.py
python labs/nmea/runtime.py
python labs/apbscore/runtime.py
python labs/apbscore/run.py apbscore
python labs/apbscore/run.py apbscore --fault
```

本地实测 Windows + WSL Ubuntu-20.04 x86_64，依赖 Python 3、Bash、GNU Make、dpkg-deb、binutils、系统 C 头文件和常用命令行工具。Windows 入口调用该名称的 WSL 发行版，Linux 入口直接执行。首次准备工具需要网络。两个 runtime 仅在各自的 `.runs/packages` 缓存固定摘要的 deb 包，不需要管理员权限。后续仿真从缓存读入校验并解到私有 `/tmp` 目录，不更改系统安装。可将另一台已验证机器的这两个缓存按原路径复制后离线重跑。镜像若无指定版本则停止。

* 从 nmea 复用四个 Ubuntu 发行包，包括 GCC/G++ 10.5 和开发库。其余两个包不会用于本项目。
* 本目录的 `packages.json` 固定五个 Debian amd64 包，包括 Verilator 5.048、Z3 4.13.3、libc6、libgcc-s1、libstdc++6。Verilator 及 Z3 经私有加载器运行。G++ 用于编译仿真模型，传入 C++20、协程和 pthread 选项。
* 上游建议 Verilator 5.028 或更新版本。本机尝试 5.032 时原版 Makefile 的 `-Wno-COVERIGN` 无法识别，遂使用 5.048 重跑。保留原版命名的告警关闭选项、`--assert` 和 `--timing`，无新增告警豁免。压缩包解出后仅在临时副本给 `sim/regress.sh` 执行权限。

## 原件与验收条件

`vendor/apbscore` 包含原版 29 个文件。许可证在该目录的 LICENSE。ZIP 摘要和每个文件的 SHA-256 见 `source.json`。上游 docs 下的图与示例日志是作者资料。本机结果在 `logs`，新运行写入 `.runs`，不会覆盖归档。日志日期为 UTC。运行前先核验完整供应树，离线审计还对照 `evidence.json` 校验平台脚本、探针与实测证据。

1. 在临时原版的 sim 下构建，用 `./regress.sh 10` 运行五类测试各十个种子。原脚本默认五个种子，这里使用上游展示的十个。50/50 通过，27,100 笔传输和 132,664 项检查，无失配。50 是运行次数，定向激励可以重复。每个测试的结论、检查数、所有桶和终止报告都纳入校验。
2. 原 Makefile 经 tee 写日志。平台直接用同样的参数再启动全部 50 次正常仿真，要求每次进程返回 0、语义部分的日志与对应文件一致，忽略性能尾行中的运行速度和内存开销。重复仿真不另计通过数。
3. 正常命令还要求上游 `./regress.sh 1 BUG_STRB` 和 `./regress.sh 1 BUG_W1C` 各自恰好返回 1。前者忽略 DATA 寄存器的字节使能，strb_test、irq_w1c_test、rand_test 各报告 43、7、158 个失配。后者把任意 INT_STAT 写入都当成清除，irq_w1c_test 和 rand_test 各报告 44、411 个失配。其余测试必须通过。原记分板每次最多打印十条错误详情，最终的 mismatches 仍计入全部失配。两组都是预期检出实验。
4. `logs/runs` 保存这三组的 60 份原始仿真输出。`logs/coverage.csv` 从它们提取 variant、test、seed、result、xfers、checks、mismatches 和 31 列命中次数。按 variant 分组，对每一列查是否至少被命中一次。三组结果都为 31/31，切勿从该数字推断检查通过。地址方向桶和两类错误方向桶合计为事务数。未对齐桶与错误桶有重叠。四个字节掩码桶统计所有已映射写入，包括对只读寄存器的写尝试。irq_asserted 按模型的期望 IRQ 电平逐拍采样。
5. 平台 `oracle.py` 按寄存器字节数组构造独立向量，`probe.sv` 只看外部引脚，并同时实例化上游协议断言。长测共有 176,081 拍、46,732 笔、16,932 次等待、8,174 个预期错误响应。遍历 12 位空间每个地址的读写，非法写后逐个读回所有有效寄存器。对 9 个映射地址分别试 16 种写掩码，另测 W1C 同拍事件、启停边界和 16 位计数器回绕。这里是两组遍历，未做所有地址、数据和时序的笛卡尔积。

## 回放与第三种故障

短测共 30 拍、13 笔。TRACE 为上升沿采样，AFTER 仅在等待沿后 1 ns 读取组合输出。count 只在选中、使能、就绪同时为 1 时递增。第 2、4 拍写入 DATA0 与 DATA1，第 6 拍用 0101 更新 DATA0 的最低和第三个字节。第 8 拍等候，第 9 拍期待读回 0x11BB33DD。第 14 拍使能与事件同拍，旧使能为 0，故第 16 拍 STATUS 仍为 0。第 18 拍有效事件与写一清除相遇，硬件置位优先。第 28 拍确认非对齐访问返回错误。

`--fault` 只在临时 RTL 的第 119 行把慢读索引的最低位翻转，运行独立短测。第 8 拍沿后已出现相邻字 0x55667788，第 9 拍成交时检查器首次报 READ_MISMATCH，仿真以 1 退出。外层仅在严格匹配这条失败路径时才返回 0 并打印 DETECTED。该故障与上游两个宏分开，无第 10 拍及以后故障数据。

## 边界

本轮运行原作者的 Verilator 分层 SV 类测试平台。此分支使用手工计数表，未执行商业仿真器、EDA Playground 副本或原生 covergroup 数据库合并。没有采用 UVM、形式证明或四态 X/Z 检查。协议断言覆盖列明的五项握手条件，仍需独立的读数据判据。时序和错误响应细节以该寄存器组契约为准。
