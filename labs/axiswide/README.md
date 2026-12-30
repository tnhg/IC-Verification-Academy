# AXI4-Stream 宽度转换与包边界

上游是 Omar Elsayed 的 [axis-stream-blocks 固定版本](https://github.com/omar1405/axis-stream-blocks/tree/f3f0aed19ed270cf4d4f6b8a2124d79e7053aed1)。[本地快照](vendor/axiswide) 原样保存全部 53 个文件、[MIT 许可证](vendor/axiswide/LICENSE) 与原始 Makefile。[源码清单](source.json) 列出[固定版本 ZIP](https://codeload.github.com/omar1405/axis-stream-blocks/zip/f3f0aed19ed270cf4d4f6b8a2124d79e7053aed1) 和每个文件的 SHA-256。先校验，再把快照复制到本次运行的临时目录。正常测试不改设计和测试台。

## 读懂一组真实传输

这里每个字节是 8 位。输入每拍最多 4 个，输出每拍最多 3 个。按从最低字节到最高字节的顺序编号。这个模块要求输入 TKEEP 必须从最低位起连续为 1，且至少有一位为 1，允许包中间出现部分有效的拍。TLAST 标记包尾。

| 拍号 | 成交的输入字节 | 输出 TDATA | 输出 TKEEP | TLAST | 接收方是否就绪 | 本拍交付字节 |
|---:|---|---|---|---:|---|---|
| 0 | 11 22 33 44 | — | — | — | 是 | — |
| 1 | 55，包尾 | — | — | — | 是 | — |
| 2 | A1 A2 A3，包尾 | 332211 | 111 | 0 | 否 | — |
| 3 | — | 332211 | 111 | 0 | 否 | — |
| 4 | — | 332211 | 111 | 0 | 是 | 11 22 33 |
| 5、6 | — | A15544 | 011 | 1 | 否 | — |
| 7 | — | A15544 | 011 | 1 | 是 | 44 55，包尾 |
| 8 | — | A3A2A1 | 111 | 1 | 是 | A1 A2 A3，包尾 |
| 9 | — | — | — | — | 是 | — |

上升沿同时看到 TVALID 和 TREADY 才算交付。背压期间发送方要保持已给出的有效信息。日志在上升沿采样，使用 s 表示输入、m 表示输出，v/r/d/k/l 依次表示 TVALID、TREADY、TDATA、TKEEP 和 TLAST。输出无效时探针把日志中的 md、mk、ml 显示成 0 作为占位，不由此推断总线电平。

[正常组](logs/axiswide.log) 第 7 拍和第 8 拍都能看见 A1，只在第 8 拍有效。第 7 拍的 A1 是这版 RTL 在本次激励下的观测值。另一个正确实现可以在该无效字节放置其他值。独立记分板只比较有效位置。归档核对脚本额外要求固定版本的教学轨迹精确复现。

[故障组](logs/axiswide.fault.log) 只在临时副本中把输出掩码寄存器写入值改成全 1。首次可见差异在第 5 拍，首次错误成交在第 7 拍。检查器先比对预期掩码，再比对有效数据和包尾。第 7 拍掩码错误导致仿真终止，后面没有故障组记录。

## 复跑与核对

运行器在 WSL 的 /tmp 下用临时目录执行 Make，避免 Windows 挂载盘和 Linux 文件系统的时间戳差异影响依赖判断。通过检查后将结果写入 .runs。Make 的时钟偏差警告仍会使本轮失败。

已配置工作区的 PowerShell 在平台根目录运行以下命令。三条命令都可离线执行。仿真使用 WSL Ubuntu-20.04 的 GNU Make、已有的 `labs/newrtl/.runtime/icarus` 和 `labs/newrtl/.runtime/python`。固定 Icarus 12.0 和 Python 3.11.13，避免跨版本随机序列和输出格式差异。

```powershell
python labs/axiswide/run.py axiswide
python labs/axiswide/run.py axiswide --fault
python labs/axiswide/audit.py
```

[运行脚本](run.py) 执行原版 `make test`，临时启动脚本只负责定位运行库、限制为 5 个并行任务和记录模拟器返回结果。未使用 quick 子集。单次完整回归设有 480 秒超时，具体用时取决于磁盘和处理器。入口检查 9 组统计、204 份构建、1255 次实际 vvp 的退出码、PASS 数据和结束标志。上游读取 PASS 行但未单独核对每次 vvp 返回码，平台增加这一步可以拒绝输出过通过标识后又异常结束的情况。每次调用分别写临时记录，完整回归结束后排序并与首轮实测摘要比对。[明细](logs/axiswide.receipts.log) 每行依次给出构建名和参数、退出码与 PASS 行。

负例只跑双包探针，要求内层 vvp 恰好退出 1，准确报告 `KEEP_MISMATCH`，且第 0 到第 7 拍与预期故障轨迹一致。外层只在这些条件都满足后报告 `DETECTED` 并退出 0。复跑写入 `.runs/`，不会覆盖 [归档摘要](evidence.json) 和 logs。离线审计不用仿真器。

如需复跑上游 CI 的静态检查，首次准备可选工具时使用上个实验已有的下载脚本。它校验并缓存工具包，无系统安装。已缓存的环境只需运行第二条命令。

```powershell
python labs/axigpio/extras.py
python labs/axiswide/run.py axiswide --all
```

[完整构建](logs/axiswide.all.log) 额外使用 Verilator 5.054 对 14 个模块做 68 组参数 lint。Verilator 4.038 无法识别上游 UNUSEDPARAM 等指令。上游 `make all` 含 lint 与完整 test，另执行 CI 中的 `scripts/ppa_report.py --check` 检查表格与已有 CSV 的一致性。没有重新生成图表、运行独立的可选 `make synth`、Vivado/Quartus 硬件流程或复测上游 PPA 数据。

## 数量和覆盖边界

| 上游测试组 | 数量 | 校验内容 |
|---|---:|---|
| axis_register | 120 | 直通、寄存、弹性缓冲与流量暂停 |
| axis_fifo | 174 | 深度、标志、整包丢弃、复位 |
| axis_width_converter | 350 | 70 组宽度配置乘以 5 种流量条件 |
| axis_mux、axis_demux、axis_arbiter | 63 + 63 + 77 | 包边界、选择与仲裁 |
| axis_async_fifo | 240 | 8 种时钟关系，最后复位周期后的累计输入和输出各 720000 项 |
| ram_sdp、ram_tdp | 84 + 84 | 双端口存储器的读写和碰撞场景 |

九组共 1255 项。上游汇总中的 clocks 和 items 是各测试台采用不同口径累加的结果。异步 FIFO 不报统一时钟周期数，表中为 0。RAM 的 items 按操作轮数计算。两项合计都不能当作宽度转换的成交字节数，也不能据此计算覆盖率。

[独立测试](probes.sv) 从接口实际接收的每个有效字节和包尾标志建立队列，和上游的 Python 周期模型相互独立。增加以下 4 项，总计 1259 项。

1. 双包实测。核对 8 个有效字节、3 次输出握手和 4 拍输出停顿。
2. 4→3 扫描。包长依次为 1 到 63，各 1 包，2016 个有效字节，819 次输入和 693 次输出。
3. 3→5 扫描。相同长度集合，1023 次输入和 429 次输出。两项扫描均有输入空隙、包中部分有效拍以及接收方背压。
4. 复位打断。受阻输出和下一包局部数据共 6 字节被清除，复位后检查旧数据不再出现，并正确接收新包 52 FA。

静态检查、重复仿真、注错与包内比较次数均不计入 1259 项。这里验证了列明的配置与用例，未证明所有参数、任意掩码或其他 AXI4-Stream 侧带信号。数字仿真无法验证亚稳态和物理跨时钟约束。
