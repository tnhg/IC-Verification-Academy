# UART 接收器的三点判决

先看 [原版](logs/uartvote.log) 第 225 行和 [故障版](logs/uartvote.fault.log) 第 35 行。D3 的三个同步样本都是 010。两份记录的判决为何不同？再看各自的第 256、66 行，核对收到的字节。

## 原件与复跑条件

[Aleksandar1567/uart-receiver-verilog](https://github.com/Aleksandar1567/uart-receiver-verilog/tree/991fd7c52769dd830b940211674890d0226aca8c) 采用 [MIT 许可](vendor/uartvote/LICENSE)，版权归 Aleksandar Petos。`vendor/uartvote/` 保留固定提交的全部 19 份原件，含文档、测试台、图示和脚本。[source.json](source.json) 记录 ZIP 与逐文件 SHA-256。教学脚本、SV 探针和日志均位于原件目录外。

实测环境为 Windows、Python 3.8+ 和 WSL 的 Ubuntu-20.04 x86-64。等效 Linux 下可使用 python3，并在第一条命令中省去 `wsl.exe -d Ubuntu-20.04 -e`。需要可执行的 `/tmp`、Bash、Python 3、make、grep、xargs、coreutils、curl、tar、dpkg-deb、libreadline.so.8、libzstd.so.1 等。在平台根目录首次联网准备便携工具，已经准备好的可复用。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/nmea/runtime.py
```

Icarus Verilog 12.0 和 vvp 来自 `labs/newrtl/.runtime/icarus`。Verilator 5.020 使用 `labs/nmea/runtime.py` 和 `packages.json` 的六份固定软件包。它们缓存在 `labs/nmea/.runs/packages`，使用时解包到独立临时目录。无需安装系统软件。准备后以下三条命令分别执行离线回归、独立故障复现和离线档案审核。

```powershell
python labs/uartvote/run.py uartvote
python labs/uartvote/run.py uartvote --fault
python labs/uartvote/audit.py
```

每次运行在临时目录工作，退出后保留 `.runs/` 下的日志和组合表。`logs/` 下的归档不会被运行器覆盖。第二行的时间采用 UTC，归档两次仿真均在北京时间 2026 年 12 月 30 日凌晨开始。离线审核只用 Python 标准库、当前项目和 `labs/nmea/packages.json`。审核既比对 [evidence.json](evidence.json) 和原件摘要，也用独立 Python 模型核对测试次数、完整子日志、样本、标志、交付时间和故障停止位置。更换工具版本可能改变原始输出，请逐项调查差异。

## 上游仿真和计数

按 [上游 CI](vendor/uartvote/.github/workflows/ci.yml) 顺序执行下列工作。共计 9 组正例，包括 5 种上游配置和 4 组独立检查。静态检查、波形比对和故障复现单列。

1. `make lint` 使用 Verilator 对三组参数执行 `--lint-only -Wall`，均无告警。
2. `make test` 用原版测试台验证复位、固定模式、随机帧、发端位时长 ±2%、错校验位、错停止位、长低电平、假起始位、中间点噪声和过载。命令只输出摘要，因此运行器另保留五次 vvp 的原始日志和退出码。两种无校验配置按设计跳过 T5。原版报告 1,238 个记分板接收字、1,313 次检查，错误为 0。
3. 按原命令编译和运行 `tb/tb_wave.v`，脚本 `scripts/wave_svg.py` 从新生成的 VCD 画出两幅波形。临时目录不含 Git 历史，核对时将两份再生文件逐字节摘要与固定版本对比。二者均相同。未执行 CI 以外的 ECP5 综合、布局布线、网表绘图或板级实验。

| 配置 | 接收字 | 检查 | 备注 |
| --- | ---: | ---: | --- |
| 8N1 | 270 | 285 | 无校验 |
| 8E1 | 286 | 301 | 偶校验 |
| 7O2 | 286 | 301 | 奇校验，两个停止位 |
| 9E1-8x | 286 | 301 | 9 数据位，8 倍采样 |
| 8N1-9600 | 110 | 125 | 低速配置，随机帧 40 个，其他配置各 200 个 |

## 四项独立检查

均用独立的引脚激励，系统时钟 100 MHz，波特率 1,562,500，每位 64 个系统周期。选择整除比便于手算，不代表实物线路的最佳波特率。各自检查资源和计数均有上限。

- [formats.sv](formats.sv) 将每个 8 位字节与线上校验位 0/1、停止位 0/1 交叉，得到 1,024 种帧。两个接收器分别按奇、偶校验解读同一根线，核对 2,048 份结果。故意制造的错误帧应引发 1,024 次校验告警、1,024 次停止位告警和两次长低电平标志。这些是预期的接口行为。
- [host.sv](host.sv) 连续发送 5A、A4，第二个字节故意配错偶校验位。对第二帧交付前一拍、恰好同拍、后一拍及暂不读取分别检查。前两种接住 A4，后两种在交付时保留旧字 5A 并报过载。读操作会清除 valid 和 overrun，其他历史标志只应在 valid 为 1 时解释。
- [samples.sv](samples.sv) 在 8 倍和 16 倍过采样下分别测试 96、4F 两个字节，对 D0 到 D7、校验位、停止位这十个位置逐个施加全部八种三点组合。共 320 行实测。用 [checks.py](checks.py) 将每行样本排序、取中值并重建数据及标志，逐行核对 [samples.txt](logs/samples.txt)。列依次为过采样倍率、发端字节、符号编号、三点同步样本、接收字节、噪声、奇偶校验错误、停止位错误。符号编号 1 至 8 对应 D0 至 D7，9 为校验位，10 为停止位。
- [timeline.sv](timeline.sv) 提供 8E1 的 11 个符号、33 次采样。`tick` 是符号编号，`cycle` 是从复位释放后第一个上升沿算起的系统时钟编号，均从 0 开始。`SAMPLE` 的 wire 是引脚电平，synced 是本拍判读的同步信号。`DECIDE` 是本次被采纳的判决，`AFTER` 为沿后 1 ns 的寄存器值。acc 是累计噪声，par 是收到的校验位，error 是输出的奇偶校验错误标志。

## 从 D3 的干扰找到错误源

执行 `--fault` 时，只在临时副本把 [uart_rx.v](vendor/uartvote/rtl/uart_rx.v) 第 119 行的多数投票改成只用中间样本 s1。用与原版相同的定向探针重放 96，其他文件保持不变。

- `cycle=290` 的输入线上有一个周期的高脉冲。在两级同步后，`cycle=292` 采到中间的 1。三个同步样本是 010。
- `cycle=296` 第一次出现判决差异。原版取 0，注错版取 1。D3 判决后两份移位寄存器值分别为 60 和 E0。两者都检测到了噪声。
- `cycle=680` 的停止位判决后发布数据。原版是 96，注错版是 9E 且偶校验出错。独立检查器报 WORD_MISMATCH，vvp 退出 1。外层复现命令只有在错误原因、时刻、采样和退出码都准确匹配时才输出 DETECTED 并退出 0。`cycle=684` 的主机读取仅存在于原版。

实验只验证给定参数与有限数字激励。三点投票不能抵抗任意波形干扰，奇偶校验也可能漏检偶数位翻转。两级同步器的数字仿真无法衡量真实的亚稳态概率或板级抗扰能力。
