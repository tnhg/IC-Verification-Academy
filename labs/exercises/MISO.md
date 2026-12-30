# 两道 SPI 从机观测题

先完成「SPI 从机 · 看四根线读出一个字节」。这里继续问两个问题。采到高阻值后，监视器究竟把什么写进了记录？若从机读回了正确数据，能否说明它独占这条线？

两题使用 [SPI 从机原件](../spislave/README.md)，MIT，提交 [3f3cad908f17d679aca7bd360ec0430fa99fe560](https://github.com/XhovaniM8/spi-register-slave/tree/3f3cad908f17d679aca7bd360ec0430fa99fe560)。不增加项目数或上游用例数。测试台独立启动两次 XSim 2023.2，使用上游默认参数。从机片选有效低，MOSI 送 8000，按 Mode 0 在上升沿采样，器件编号为 B5。时钟为 100 MHz，串行时钟为 12.5 MHz。数字激励在系统时钟下降沿改变，避开 DUT 的采样沿。位采样点放在串行上升沿后 1 ns，初始复位、片选保持以及输入驱动与观测的顺序可在测试台逐行核对。

## 预测一 · 撤选后，谁还看得到 Z

[测试台](src/miso-release.sv)第 15 行有一个监视器副本。把原始引脚、监视器所见、期望各列一栏，先确定每个检查分支什么时候会执行，再读 [XSim 输出](logs/miso-release.log) 的第 47–53 行。

| 时间 | 原引脚 pin | 副本 seen | 期望 want | 先存入 bit 的两列 | 普通不等 | 四态不等 |
|---|---|---|---|---|---|---|
| 121 ns | 0 | 0 | 0 | 00 | 0 | 0 |
| 761 ns | 1 | 1 | 1 | 11 | 0 | 0 |
| 1401 ns | Z | Z | Z | 00 | X | 0 |
| 1411 ns | Z | 0 | Z | 00 | X | 1 |
| 1421 ns | Z | 1 | Z | 10 | X | 1 |
| 1431 ns | Z | Z | Z | 00 | X | 0 |

[原版顶层](../spislave/vendor/spislave/rtl/baby_spi_top.v)第 35 行在撤选后释放输出。两个错误值都只注入监视器副本，原引脚另有逐点自检。普通 `if (watched != want)` 在条件为 X 时不会执行真分支。两侧都转成 bit 只报第二次。`!==` 两次都能查到。得到 `RESULT loose=0 binary=1 strict=2`。

## 预测二 · 两颗器件同时驱动，数据会错几次

[测试台](src/miso-share.sv)第 16–18 行创建一条额外的 tri 解析线。第一路由原版从机的 MISO 驱动，第二路来自教学测试台。等强驱动下，只有一路有效时由该路决定电平，两路冲突则解析为 X。逐行读取[实测第 47–56 行](logs/miso-share.log)，将四个刻意重叠的采样点拆开。

| 时间 | ID 位 | 引脚 | 第二路 | 解析值 | 先存 bit | 重叠 | 四态数据错 | 二态数据错 |
|---|---|---|---|---|---|---|---|---|
| 841 ns | 6 | 0 | 0 | 0 | 0 | 是 | 否 | 否 |
| 921 ns | 5 | 1 | 0 | X | 0 | 是 | 是 | 是 |
| 1001 ns | 4 | 1 | 1 | 1 | 1 | 是 | 否 | 否 |
| 1081 ns | 3 | 0 | 1 | X | 0 | 是 | 是 | 否 |

[寄存器组](../spislave/vendor/spislave/rtl/spi_regs.v)第 19 行定义器件编号为 B5，测试台也独立给出期望 10110101。原引脚全部八个数据位都符合预期。这里统计重叠的采样点数，四个点属于一个连续驱动区间。测试台知道两路使能，所以即使电平相同也能检查所有权。得到 `RESULT overlap=4 wrong=2 binary=1`。

撤选后曾确认两路都为 Z，随后在 1411 ns 第二路合法接手。此时第一路为 Z、总线为 1。要求每次撤选后整条总线都为 Z，会误报这种合法交接。测试台只对数字仿真中给定强度的解析结果负责。没有把 X 外推为物理损伤或具体板级电压。

## 复跑

在平台根目录执行。真实回归需要 Vivado 2023.2 的 xvlog、xelab、xsim 已在 PATH。审计只读取源码和归档。运行器先验证 [SPI 原始清单](../spislave/source.json) 与三个 RTL 摘要，只复制原件到独立临时目录。两个顶层分别编译，`xelab -mt off`，`xsim -sv_seed 1 -runall`。日志头包含练习文件 SHA-256、上游提交与三份原件 SHA-256。常规复跑只写 `.build/`，不覆盖归档。

```text
python -B labs/exercises/run.py miso-release
python -B labs/exercises/run.py miso-share
python -B labs/exercises/run.py miso-release --audit
python -B labs/exercises/run.py miso-share --audit
python -B labs/exercises/audit_miso.py
```

独立审计逐项比对源码与归档摘要。另在内存中构造 30 份改坏的记录，确认丢行、换模块、时间错误、驱动错误及假结果均被拒收。若维护者有意使用 `--record` 重录，核对归档后同步更新题库的 sourceSha 与 logSha。两题都要求平台同版 `labs/spislave/` 同时存在。
