# 游程压缩与帧尾边界

把连续相同的样本写成一条“数据、重复次数、是否帧尾”的记录，就得到了游程编码。比如一帧 `A A A B B C` 会输出 `A 3 0`、`B 2 0`、`C 1 1`。这里的数据宽度是 32 位，重复次数是 8 位，最大值为 255。一帧有 256 个 A 时，应该输出 `A 255 0`、`A 1 1`。第二段才结束这帧。

## 第一次准备与复跑

在平台根目录执行。实测使用 Windows 上的 WSL Ubuntu-20.04 x86-64、Python 3.8、GNU Make、Icarus Verilog 12.0 和 Yosys 0.52。Linux 可以直接运行 Python 命令。Windows 运行脚本会自动转交指定发行版的 `/usr/bin/python3`。

**正常组默认同时跑仿真和综合。** 若已准备以下两套共享缓存，可直接跳到复跑。首次准备需网络、curl、tar、dpkg-deb、libreadline.so.8、libzstd.so.1 和可执行的 /tmp。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/apbtimer/extras.py
```

1. 第一行按[站内环境说明](../newrtl/README.md)准备 `labs/newrtl/.runtime/icarus`。Linux 使用 `bash labs/newrtl/setup.sh`。该共用安装器也为其他实验准备独立 Python 与 cocotb，本项目只使用其中的 Icarus 和运行库。
2. 第二行按[固定下载清单](../apbtimer/packages.json)准备 8 个 Debian trixie amd64 包，包含 Yosys 0.52-2、ABC 及依赖，校验长度和 SHA-256 后缓存至 `labs/apbtimer/.runs/packages`。正常组运行时在独立临时目录解包，通过私有加载器调用工具。没有全局安装。故障组只用 Icarus。

```powershell
python labs/rle/run.py rle
python labs/rle/run.py rle --fault
python labs/rle/audit.py
```

默认命令从新临时目录执行上游 `make test` 和 `make synth`，再跑独立探针。复跑日志写入 `labs/rle/.runs/rle.log` 和 `rle.fault.log`，正常组通过后还会在此写出 `limits.runs` 和 `mixed.runs`。归档位于 [logs](logs/)，复跑不会覆盖。离线审核只需平台文件与 Python 3.8 或以上，不依赖仿真器、网络或本地包缓存。

## 先观察输入是否成交

[定向测试台](timeline.sv)连续提供两帧相同的 `a5a55a5a`，第一帧 256 个，第二帧只有 1 个。打开[正常日志](logs/rle.log)，搜索 `TRACE tick=255`。每行在下降沿驱动信号，等组合逻辑稳定后、下一个上升沿到来之前采样。tick 是本实验的采样序号，未声明统一时间单位。

| 字段 | 读法 |
|---|---|
| rst_n | 异步低有效复位。第 0 拍处于复位 |
| sv、sr、sd、sl | 输入有效、可以接收、原始样本、是否最后一个样本 |
| mv、mr、md、mc、ml | 输出有效、下游就绪、数据、重复次数、是否最后一段。md、mc 和 ml 记录引脚原值，仅在 mv 为 1 时构成有效记录 |
| take、send | 输入和输出各自的 valid 与 ready 相与。非复位时，上升沿完成对应传输 |
| samples、runs | 上升沿之前硬件已经接收的样本数、已经交付的记录数 |

| 拍号 | 实测现象 |
|---|---|
| 255 | 沿前 samples=254，沿上接收第 255 个样本 |
| 256 | 计数已满。第 256 个样本带 sl=1，但 sr=0。旧段尚未亮出 mv，不能记成输出 |
| 257、258 | 旧段有效，mc=255、ml=0。下游暂停，输入仍保留刚才的最后一个样本 |
| 259 | 下游接走旧段，本拍仍不接收输入 |
| 260 | 终于接收第 256 个样本，它单独形成第一帧末段 |
| 261 | 下游接走第一帧末段。第二帧已提出，仍在等候 |
| 262、263 | 先接收第二帧的单个样本，下一拍交付这一帧。数据相同也不能跨帧合并 |
| 264 | samples=257、runs=3，输出为空闲。md 仍有旧值，mv=0 使它无效 |

[负例](logs/rle.fault.log)只改变临时 RTL 副本。第 40 行遇到 `s_valid && !s_ready` 且计数已满时，错误地把还未接收的 `s_last` 写入旧段。两份记录到第 256 拍沿前完全一致。第 257 拍旧段第一次有效，ml 已错误地变成 1。测试台在上升沿前报出 `EARLY_LAST`，没有等待下游就绪，也没有后续实测拍。vvp 应退出 1，外层脚本只有核准了前面全部采样、指定报错和退出码才打印 `DETECTED rle` 并返回 0。

## 验证范围与证据

上游 [vrctsssundaram/run-length-trace-compressor](https://github.com/vrctsssundaram/run-length-trace-compressor/tree/e7fedcefc39cfa2f8ed8e143160e30a5e23f5a0b) 采用 [MIT 许可](vendor/rle/LICENSE)，作者 Sundaram S S。`vendor/rle/` 完整保留 11 个原始文件。提交、固定下载地址、归档及每个文件的 SHA-256 见 [source.json](source.json)。平台代码和输出摘要见 [evidence.json](evidence.json)。

上游 [CI](vendor/rle/.github/workflows/rtl.yml) 的两个目标均在本地跑通。上游测试台验证 6 个输入、3 条输出、压缩次数、暂停保持和帧尾。Yosys 通用综合得到 398 个单元，两次 CHECK 均为 0 问题。上游 `docs/RESULTS.md` 记录的是较早提交 c74a34d，本次证据来自固定版本 e7fedce 的实跑。正常日志时间为 UTC 2026 年 12 月 29 日 18 时 58 分，对应北京时间 12 月 30 日 02 时 58 分。

通过数按 1 套原始自检和下列 4 项独立正例计。综合与注错另验。

| 平台探针 | 激励和检查 | 实测结果 |
|---|---|---|
| limits | 让同一数值跨越连续多帧，帧长取 1 到 257 的每个整数，再加 509、510、511、512 | 261 帧，35,195 个样本，269 条记录 |
| mixed | 三种 32 位值组成长度 1 到 6 的全部 1,092 个非空短帧，再加 48 个固定种子长帧，插入输入间隔与输出暂停 | 1,140 帧，39,703 个样本，4,705 条记录 |
| reset_probe | 在收集相同值、因数值变化转为输出、末段暂停这三种状态拉低异步复位。在下一时钟沿之前检查清空效果，再送一个新帧 | 三种中断均通过，计数重新从 0 开始 |
| timeline | 连续相同值跨越饱和边界和帧边界，检查每拍信号与计数 | 265 个采样点，257 个样本，3 条记录，2 帧 |

[replay.sv](replay.sv) 只保存实际交付的输出，另检查暂停时保持、帧尾和计数。`blocked` 按每拍未成交的有效输入计，`held` 统计输出有效但被暂停的拍数，`terminal_held` 是其中带帧尾的拍数。[cases.py](cases.py) 分两层复核 [limits.runs](logs/limits.runs) 与 [mixed.runs](logs/mixed.runs)。先按记录展开数据并在每个帧尾切分，逐帧与原输入核对。随后按原始样本连续分组，每 255 个拆段，比较精确输出。这样既能抓到帧尾错位，也能区分相同的 256 个样本被压成 255 加 1 或提前拆成 254 加 2。离线审核重新生成激励并解压两份实测记录，同时检验日志顺序、退出状态及逐拍时间线。

本项目 RTL 只实现压缩，解压属于平台参考模型。测试假定每个非空帧的最后一个样本带有 sl，源端会持有未获准的请求。若计数已满、当前帧未结束且不再提供后续输入，设计会等待新有效样本触发输出。没有超时自动刷新约定。未做无限长序列证明、32 位状态计数回绕、布局布线、器件时序或实板验证。
