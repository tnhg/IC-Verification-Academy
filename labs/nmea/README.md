# NMEA 语句过滤、功能覆盖与暂停断言

先读 [正常日志](logs/nmea.log) 中最后一段 TRACE，再看 [注错日志](logs/nmea.fault.log)。第 4 拍时队头是 A1，接收器还没准备好。第 5 拍若 valid 保持为 1，却换成了 B2，能不能只靠 valid 看出来？

## 原件与验收范围

[上游固定版本](https://github.com/G1974/nmea0183-fpga/tree/efe5dc0a90f7a573bba1227a7238025228c12f85) 由 George Kostopoulos 按 [MIT](vendor/nmea/LICENSE) 许可发布。vendor/nmea 下是原始 ZIP 中全部 20 个文件。已比对首次检索和固定提交 ZIP 的每个文件。[source.json](source.json) 记录提交、下载地址、归档及逐文件 SHA-256。仿真只读原件，临时副本用于编译和故障实验。

验证对象是 UART 收发、NMEA 0183 语句检查和解码、语句缓冲的数字逻辑。比如 HDT 携带航向，DPT 携带深度，RMC 含定位和速度等信息。收到一句话时，解析器先把字节写进 FIFO 的待定区域。校验值和结尾通过，才把整句交给读端。检查失败就撤销。即使一句话的内容有效，缓冲区装不下时也可能丢弃整句。

实测于 2026-12-30（UTC+8），每份归档日志开头记录 UTC 时间。按[上游 CI](vendor/nmea/.github/workflows/ci.yml) 的 sim 分支运行全部四个检查目标，另跑上游 wave。使用 Ubuntu 24.04 仓库的 [Verilator 5.020-1](https://packages.ubuntu.com/noble/verilator)，与该 CI 的选择一致。验证范围不含 FPGA 分支、综合、布线、下载、板级电气测试或整份 NMEA 标准符合性认定。未对 README 提及的作者手工注错逐项复现。

## 从平台根目录运行

~~~sh
python labs/nmea/audit.py
python labs/nmea/runtime.py
python labs/nmea/run.py nmea
python labs/nmea/run.py nmea --fault
~~~

- 第 1 行只需 Python 3.8 或更新版本，离线复核归档，检查逐项证据和计数逻辑。
- 第 2 行是一次性的下载或校验。在 Windows 或 Linux 上通过 HTTPS 获取 [packages.json](packages.json) 锁定的 6 个 Ubuntu amd64 软件包，共 41,849,614 字节，缓存至 labs/nmea/.runs/packages。每包检查字节数和 SHA-256。缺包时复跑命令会提示准备依赖。离线使用可把已验证的 6 个文件原名放进该目录。下载器会依次尝试 Ubuntu 主站、阿里云和清华镜像。若提示文件损坏，只需移走缓存中提示的对应文件再执行准备命令。
- 第 3、4 行使用 WSL Ubuntu-20.04 x86_64 或等效 Linux，已测 Python 3.8、GNU Make、dpkg-deb、binutils 和系统 C/C++ 开发环境。Ubuntu 20.04 需要常规 build-essential 及其编译器运行库，包括 libisl22、libmpc3、libmpfr6、libgmp10、libzstd1 和 zlib1g。Windows 脚本会按发行版名调用 wsl.exe。每次把 6 个包解压到新的临时目录，分别调用本地 GCC 10.5 和仅用于 Verilator 进程的 Ubuntu 24.04 加载器。没有安装系统包或替换系统 glibc。临时构建需要可执行且路径无空格的 Linux 临时目录。完整重跑需数分钟。
- 正常结束打印 PASS nmea，故障实验捕获指定证据后打印 DETECTED nmea。复跑输出到 .runs/nmea.log 和 .runs/nmea.fault.log。不会覆盖 logs 下的教学归档。波形仅在构建期间生成，日志保存长度和摘要，避免分发大文件。需自行查看 VCD 时，可在另一个上游工作副本安装相同版本工具后执行 make -C sim wave，查看 sim/tb.vcd。

## 怎样核对 11 项

| 层次 | 实跑内容 | 计入项数 |
|---|---|---|
| 上游 lint | 顶层和 RTL 以原参数严格检查 | 0 |
| 上游 test | 2000 条随机语句加 2 条定向语句，1407 条有效、595 条错误，1407 条转发 | 1 |
| 上游 test_ovf | FIFO 深度 128，输出速率降到 57600。600 条随机加 2 条定向，444 条有效，342 条转发，102 条丢弃，158 条错误 | 1 |
| 上游 regress | 参数 SEED=1 到 8，每轮 1000 条随机语句，8 轮全部通过。归档中 8 轮的 22 个桶计数逐项相同 | 0 |
| 上游 wave | 20 条随机加 2 条定向，命中 14 个桶并生成波形 | 0 |
| 平台追加 | 使用同一原始可执行程序，同时传入测试台 +SEED=N 和仿真器 +verilator+seed+N，每轮 1000 条随机加 2 条定向。8 轮通过，8 份直方图各异 | 8 |
| 平台追加 | 4 字节 FIFO 的 26 拍事务、额外 SVA 和 Python 独立对照检查 | 1 |
| 平台负例 | 只运行人为改错的独立探针，要求首次错误出现在第 5 拍 | 0 |

正常日志有 19 份来自上游测试台的真实功能覆盖报告。原始回归与补充回归都必须成功，计分只保留后者这 8 轮。这些轮次不代表统计独立样本。两个直方图相同不能证明逐条输入相同，参数编号不同也不能证明激励不同。

## 22 个桶描述了什么

[测试生成器](vendor/nmea/tb/nmea_tb_pkg.sv) 给选择的场景计数。4 种消息、3 种结束符选择、6 个纬度小数位数、1 个空位置场景、8 种注错选择（含不注错）合计 22 个桶。每条随机语句会命中多个桶，所以不能把 22 个计数求和作为总语句数。

主测中 517 条 RMC 由 460 条带纬度的语句和 57 条位置为空的语句组成。注错选择 INJ_NONE 有 1405 次，加 2 条定向语句后共有 1407 条有效。测试台记录结束符选择后，还可能把语句截断或破坏结尾。这里统计的是生成器选择，未覆盖所有接收端事件、交叉组合或 RTL 分支。13 条上游绑定断言开启，不能据此声称每条前件都已触发。13 条分布在解析器 9 条、FIFO 3 条、UART 发送器 1 条。

[测试台第 283 行](vendor/nmea/tb/tb_nmea_core.sv#L283) 只在随机数量达到 500 时强制检查空桶。短波形测试缺少纬度小数位数 0、1、2、5 和四类注错选择。即使出现 TEST PASSED，也要继续看缺口以及此次运行的验收目标。

## 一个具体错误如何被抓住

[额外的覆盖门槛实验](logs/coverage-gap.log)对上游测试执行 `make -C sim test N=500 ERR=0 SEED=7`。此时 502 条好语句都转发成功，没有 FIFO 溢出，但七类错误没有激励。测试台按约定拒绝本轮，Make 返回 2。这个负例用来检查覆盖门槛，独立于默认的 11 个通过项及下文的断言实验。日志已将临时路径替换为 `<work>`。

独立 [probe.sv](probe.sv) 直接驱动 FIFO，字节用于隔离时序，不代表真实 NMEA 文本。上升沿之前打印 TRACE，wr 或 valid 为 0 时，相应数据栏的 00 是占位值。

- tick=3 提交 A1、B2、C3。tick=4 读端暂停，正常到 tick=6 才成交 A1。
- tick=8 同拍撤销 D4 并写入 E5。tick=9 再提交 F6，随后依次读到 E5 和 F6。
- tick=12～16 尝试写入 5 个字节，深度只有 4。tick=17 看到溢出，之后仍能读到新提交的 7A。
- tick=22 为同步复位，采样时仍能看到旧的 88。该上升沿清空队列，下一拍看不到旧字节。tick=24 只成交新的 99。

故障实验只修改暂存目录中 [nmea_fifo.sv 第 68 行](vendor/nmea/rtl/nmea_fifo.sv#L68)，将读条件 rd_valid && rd_ready 变为 rd_valid || rd_ready。第 4 拍没有握手，读指针却前进了一格。第 5 拍 valid 仍然为 1，数据已变成 B2。上游 [a_rd_stable](vendor/nmea/tb/nmea_sva.sv#L50) 仅要求下一拍仍有效。平台的 a_hold_byte 同时检查 $stable(rd_data)，当场报错。这只说明该条 valid 断言在这个采样点无法区分两者，不能推导完整上游记分板也无法发现此错。

[checks.py](checks.py) 重建 26 拍各自的激励、可见数据和溢出标志。负例必须前 5 个采样点一致、第 6 个采样点即 tick=5 命中指定错误，且出现预期的断言、进程退出码与终止位置。编译失败、其他断言、未触发或提前退出均不算检出。
