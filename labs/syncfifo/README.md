# 同步 FIFO 里的同拍请求

对照第 1、6、9 拍。三次读写请求都同时到来，第 1 拍只写，第 6 拍只读，第 9 拍两件事都做。答案取决于上升沿到来前的占用量。

## 来源与边界

[固定版 sync-fifo-verilog](https://github.com/sindhelohitaksh/sync-fifo-verilog/tree/910320179f77c9fd10a5a360f47b815938b0eb7d) 的 13 份原件全部在 `vendor/syncfifo/`，含 [MIT 许可](vendor/syncfifo/LICENSE)、版权声明、图示、测试计划和 CI。上游作者为 sindhelohitaksh。`source.json` 列出 ZIP 及逐文件 SHA-256。原件没有修改，教学脚本、两份 SV 自检和归档记录在该目录外。

本实现是同一个时钟下的寄存器读输出 FIFO。深度取不小于 2 的二次幂。本轮额外检查仅用 8 位数据和深度 2、4、16。没有检查跨时钟域、任意深度、综合后时序、物理实现或全部数据位组合。其他 FIFO 可能允许满时交换、空时直通，建模前请先读对应接口规范。

## 在平台根目录复跑

Windows 使用 Python 3.8+ 和 WSL 的 `Ubuntu-20.04`。也可在同等 x86-64 Linux 环境用 `python3`，首行去掉 `wsl.exe -d Ubuntu-20.04 -e`。需有可执行的 `/tmp`、Bash、Python 3、GNU make、coreutils（含 timeout）、grep、curl、tar、dpkg-deb、libreadline.so.8、libzstd.so.1 等。第一次联网准备便携环境，已准备过的可直接复用。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/nmea/runtime.py
```

首行取固定版本到 `labs/newrtl/.runtime`，本项目仅用其中 Icarus Verilog 12.0 和 vvp。第二行校验并缓存 `labs/nmea/packages.json` 指定的 6 个包。运行时在独立临时目录解包并使用 Verilator 5.020 做 lint，无需系统安装。仿真不联网。三个命令分别做完整回归、独立故障复现和离线核对。

```powershell
python labs/syncfifo/run.py syncfifo
python labs/syncfifo/run.py syncfifo --fault
python labs/syncfifo/audit.py
```

每次复跑写 `labs/syncfifo/.runs/`。只读证据在 `logs/`，第二行是实测起始 UTC 时间。临时目录与 VCD 在检查后清理。离线核对只使用 Python 标准库、项目文件和 `labs/nmea/packages.json`。它核对原件和 `evidence.json` 的摘要、CI 输出、每个故障的内部错误统计、独立向量生成结果、实测位置矩阵与逐拍时序。离线核对不启动模拟器。更换工具可能改变诊断、输出格式或随机序列，请重新评估差异。

## 计数与判据

正例共 14 组，其中 10 组来自原仓库，另有 4 组独立检查。归档见 [完整日志](logs/syncfifo.log)。上游 CI 的三个目标均在原始 Makefile 上运行。

1. `make test` 完成 T1 至 T10，含复位、满空保护、并发、回绕及深度 16 和 4 的两组 10,000 拍随机测试，种子 1。运行器也检查原始日志和波形文件。
2. `make mutate` 对原作者故意设置的四个宏分别重跑。BUG_1 无视满，BUG_2 无视空，BUG_3 误判满，BUG_4 写优先漏读。每个 BEGIN/END 区间内的 FAIL 和子 make 的非零退出属于预期负例。运行器核对四份完整原始输出，要求均出现首个不匹配，最终错误计数依次为 28103、20902、76304、40274，外层目标成功。连锁错误计数不能当成独立测试数量。
3. `make lint` 额外要求 Verilator 版本正确且没有诊断，跳过此步骤会导致回归失败。

独立检查的前三组由 [vectors.py](vectors.py) 用 Python deque 生成。接纳条件取操作前的队列长度，预期数据来自队首。[replay.sv](replay.sv) 每拍在上升沿后 1 ns 比较 count、full、empty 和读输出，要求末尾排空且写入总数等于读出数加复位丢弃数。

| 组别 | 实测拍数 | 验证范围 |
| --- | ---: | --- |
| short | 133381 | 深度 2，枚举七种固定操作构成的全部五拍历史，共 16807 条。含初始复位、排空和空读检查 |
| matrix | 4160 | 深度 4，沿前 8 种读指针 × 5 种占用量 × 8 种复位、写、读组合，共 320 个观测点。总拍数含状态准备与收尾 |
| pressure | 8200 | 深度 16，种子 2026，8192 拍压力激励加初始化和收尾 |
| timeline | 19 | 独立 SV 模型演示阻塞、并发、指针回绕与复位。写 9 次、读 8 次，复位丢弃 1 项 |

[位置矩阵](logs/positions.txt) 的列依次为沿前 rp、wp、count，三位控制 `{rst_n,wr_en,rd_en}`，写数据，沿后 count 和读输出。数据以十六进制表示。硬件实测的 320 组组合均唯一，逐行与参考模型相符。该组合集合只代表指定控制维度。

## 怎样读一次失败

[timeline.sv](timeline.sv) 在下降沿驱动，TRACE 记录下一上升沿前状态，AFTER 记录上升沿后 1 ns 的状态。wp 和 rp 是 3 位指针，低 2 位寻址。m0 至 m3 为存储内容。复位清指针和读输出，存储中残留的值不能代表仍然有效。

- 第 6 拍满，读出 A1，但写 E5 被挡。第 7 拍重试后才写入。
- 第 9 拍沿前有效队列为 C3、D4、E5，读输出为 B2。两个请求都应成功。原版沿后有效队列是 D4、E5、F6，读输出更新为 C3。
- [独立故障日志](logs/syncfifo.fault.log) 只打开原件里的 `-DBUG_4`。第 9 拍物理槽仍与原版相同，但读指针停在 2，C3 没有出队，count 变成 4，读输出仍是 B2。模拟器在该拍以 1 退出。外层命令仅在准确复现 `QUEUE_MISMATCH`、预期数值、时间和退出码后返回 0 并输出 DETECTED。没有第 10 拍的故障数据。
- 在原版第 11 拍，wp 从 7 走到 0，rp 为 5。按 3 位减法，占用量仍是 3。到第 15 拍，空读被拒绝，读输出保持 18。第 17 拍同步复位使队列清空，槽 0 仍留有 29。

从 [RTL](vendor/syncfifo/rtl/sync_fifo.v) 第 19–44 行看空满与允许条件，再对照第 52–74 行中两个不同的同时读写分支。最后比较 [上游测试台](vendor/syncfifo/tb/tb_sync_fifo.v) 的移位参考模型和平台的 deque，两者都需要先保存请求到来前的状态。

## 满写触发与次拍采样

正常重跑还会执行 [witness.sv](witness.sv)，使用未改动的 2 深度 RTL 和仅定义 BUG_1 的版本。分别运行长度 2 至 6 的所有写请求，始终禁止读，每条轨迹前复位。两组各 124 条轨迹、640 个非复位沿。每次生成 `.runs/witness.log`，校验通过后才保留。随包[归档](logs/witness.log)与个人实跑独立存放。

前件在沿前满且请求写入时成立。每串只考察第一次触发，后件读下一拍沿前值。若恰在末拍触发，就算待定。故障版的指针会在满时继续前移，2 位计数可回绕。沿后 1 ns 的值仅用于定位，不能算作下一采样沿。详细边界见[交叉验证](../../research/round20/cross/README.md)。
