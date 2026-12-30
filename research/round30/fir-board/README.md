# Basys 3 自检的复位风险与教学修订

**仅将修订版用于下述按键条件下的数字仿真练习。** 上游原件留作对照。原件能生成位流，仍有异步复位进入块 RAM 的风险。两版均未连接硬件、下载或烧写，未观察实际按键、指示灯和板卡时钟。下文“通过”只指明确列出的检查。

建议先打开[原版的默认 DRC](reports/original/drc.rpt)第 27–39 行。想一下，表里有 21 项，能否直接写成“发现 21 个错误”？再看[放宽显示数量上限后的专项报告](reports/inspect/drc_async.rpt)第 27–31 行。

## 一键复跑课堂实验

从平台仓库根目录运行。离线审计只需 Python 3 和已收录的 64 个 FIR4 原件。仿真使用平台已有的 Ubuntu 20.04、Icarus 12.0 与 Python 3.11.13 缓存。Windows 入口自动调用 WSL，脚本不安装工具、不访问硬件。

```text
python -B research/round30/fir-board/audit.py
python -B research/round30/fir-board/test_evidence.py
python -B research/round30/fir-board/simulate.py --compact
```

[simulate.py](simulate.py) 分别在两个独立的副本中运行上游 `make -f Makefile.de2 basys3-top extended-bist` 和[课堂探针](button_tb.sv)。前者覆盖封装的上电、重启、数据故障、看门狗、恢复和空 ROM，以及共享自检模块的两轮正负测试。它们在数字仿真中均符合上游预期。脚本另核实每次退出码、事件顺序、完整文本摘要。去掉 `--compact` 可查看详细输出，改成 `--keep` 则把本次两份副本及日志保留在脚本旁的 `.runs/tb-…` 下。末行的 PASS 表示两条对照轨迹都与预期一致。

[上游板级说明](../../../labs/fir4/vendor/fir4/docs/basys3-bringup.md)的第一阶段还包含 `python3 scripts/generate_extended.py --check` 和 `make -f Makefile.de2 check`。前者每次构建前在副本内执行，后者的完整上游回归见平台另存的 [full.log](../../../labs/fir4/logs/full.log)。本文件夹的独立仿真只取其中两个目标再加课堂探针。未执行第二阶段的硬件操作和第三阶段的实物验收。

## 复位时，先问按键要保持多久

[上游顶层](../../../labs/fir4/vendor/fir4/fpga/basys3/basys3_top.v)的两级寄存器上电为 00。按键一按下，寄存器异步清零，送向自检逻辑的 rst 立即有效。按键放开后要经过两个上升沿才能解除 rst。异步断言仍可能在时钟沿附近改变组合逻辑的输入。仅看同步释放不能评价断言过程。

[修订顶层](revision/basys3_top.v)保留两级寄存器的初值和 ASYNC_REG 属性，改为每个上升沿移入按键的反相值。全部差异见[单文件补丁](revision/sync.patch)。FIR、共享 BIST、ROM、约束、原始测试和构建脚本均未修改。练习假设 100 MHz 时钟持续运行，按钮按下时为高，按下至少稳定覆盖三个上升沿，在远离有效沿的位置改变。释放后也要给足采样时间。

|按下前已正常运行|原版|修订版|
|---|---|---|
|按下后的第 1 个上升沿|自检清状态|第一级采到按下，第二级仍为旧值|
|第 2 个上升沿|保持清零|第二级更新，沿后 rst 有效|
|第 3 个上升沿|保持清零|自检和流水寄存器清状态|
|释放后第 2 个上升沿|沿后 rst 撤销|沿后 rst 撤销|
|两个上升沿之间的 3 ns 高脉冲|捕获并重启|没有采到，保留完成状态|

该改动适用于允许等待采样的人工重启操作。它不提供无时钟紧急复位、短脉冲捕获、按键消抖或板级抗亚稳态保证。真实机械按键可能多次触发，亚稳态也可能延长可见响应。该实验不用于验证这些物理效应。

### 看两次现场记录

- [原版日志](reports/original/simulation.log)和[修订版日志](reports/revision/simulation.log)中的 PRESS 给出按下后的首次清零沿。INTERRUPT 记录发起操作前所等到的状态，随后在下一个上升沿后按指定偏移按下。已退休计数分别为 37、1,023、3,071、4,096，最后一处位于排空阶段。每次都检查旧有效位和计数能清掉，新一轮从冲激样本重新开始。
- 探针只允许一笔在途。每次输入被接受时独立计算最近四个有符号样本按 1、3、3、1 加权的和，每次输出成交时同时核对完整结果和量化结果。把编号从 0 开始的第 60 项参考值最低位翻转，算术检查仍正确，BIST 在第 61 次比对发现差异，成功退休停在 60。恢复该字并重启后，全部 4,096 项完成。
- 最后一个 3 ns 短脉冲刻意违背课堂按钮保持条件。两版产生不同结果是本次改动必须披露的行为差异。不能以长按通过主张两版完全等价。

## 从布线报告定位风险

[固定提交 fd5a9d1](https://github.com/Albin-cleatus/fixed-point-fir-rtl/tree/fd5a9d164efe89226ded684aa08eb67d785291bf)以 [MIT](revision/LICENSE) 许可提供源文件和自检向量。[原件清单](../../../labs/fir4/source.json)锁定 64 份文件。按键教学修订保留原始版权和许可，单独放在 revision 目录。Vivado 2023.2 的[器件预检](support.log)识别出 xc7a35tcpg236-1，实际构建日志记录了综合与实现许可。以下是本机采集的结果。

|构建和证据|建立裕量 WNS|保持裕量 WHS|默认 DRC|专项 REQP-1839|
|---|---:|---:|---|---|
|[上游原命令](reports/original/console.log) · [时序](reports/original/timing.rpt)|+3.338 ns|+0.160 ns|[20 条风险和 1 条限额提示](reports/original/drc.rpt)|未另查|
|[原件复跑](reports/inspect/console.log) · [时序](reports/inspect/timing.rpt)|+3.338 ns|+0.160 ns|[同上](reports/inspect/drc.rpt)|[52 个相关端点](reports/inspect/drc_async.rpt)|
|[教学修订](reports/revision/console.log) · [时序](reports/revision/timing.rpt)|+3.307 ns|+0.122 ns|[0 项](reports/revision/drc.rpt)|[0 项](reports/revision/drc_async.rpt)|

每次运行都先完成[原 Tcl](../../../labs/fir4/vendor/fir4/fpga/basys3/build.tcl)。后两次在同一 Vivado 会话内，等原位流写完才把 REQP-1839 的显示上限提高至 1,000，并另出扩展报告。[取证脚本](inspect_board.tcl)没有更改规则严重性、豁免项、XDC 或实现策略。第一次命令行严格使用 `vivado -mode batch -source fpga/basys3/build.tcl`。

- 默认 DRC 中，CHECK-3 是达到单条规则显示上限的提示。其余 20 个是已展示的 REQP-1839。重新查看同一规则时，4 个 RAMB36E1 各有 12 个地址输入 ADDRARDADDR[3] 至 [14] 和 1 个使能 ENARDEN 受影响，总计 52 个端点，指向同一个异步复位源。不要把 20 和 52 相加。
- [原版扇出](reports/inspect/fanout.txt)中的 56 个 RAM 引脚还包括 4 个 REGCEAREGCE，这 4 个没有被该规则列为违规。被点名的 RAM 都来自 [fir_bist4096.v](../../../labs/fir4/vendor/fir4/fpga/common/fir_bist4096.v) 的自检 ROM。工具指出异步控制可能影响存储内容或读值，默认静态时序不会覆盖该风险。这里掌握的是结构风险证据，未观测到实物存储损坏。
- [fir4_pipeline.v](../../../labs/fir4/vendor/fir4/rtl/fir4_pipeline.v) 本身不包含 ROM。上述 52 个端点都在自检外壳。板级集成时，同一个复位末级也扇出到 FIR 内 103 个 FDRE 的同步 R 引脚，因此不能把风险说成与整机运行无关。[修订后的扇出](reports/revision/fanout.txt)仍然存在，两级按键寄存器的实现由 [FDCE](reports/inspect/board.txt) 变为 [FDRE](reports/revision/board.txt)。改变的是复位信号产生的时序。
- 100 MHz 对应 10 ns。三次建立、保持均各检查 499 个端点，失败为 0。脉宽检查 175 个端点，最差裕量 +4.500 ns。两份额外报告显示[原件 323](reports/inspect/routes.rpt)、[修订 324](reports/revision/routes.rpt) 条需布线的网络全部完成，布线错误为 0。两份[原版](reports/inspect/utilization.rpt)和[修订版](reports/revision/utilization.rpt)资源量相同，126 个 LUT、170 个寄存器、4 块 RAMB36E1、0 个 DSP、18 个封装 I/O。这些结果不代表板级最高时钟频率。

## 引脚、时序范围和 ROM

[Digilent Basys3 Rev B 主约束](https://github.com/Digilent/Basys3/blob/master/Resources/XDC/Basys3_Master.xdc)所列时钟 W5、中心按键 U18、16 颗 LED 与[项目 XDC](../../../labs/fir4/vendor/fir4/fpga/basys3/basys3.xdc)及两份布线后 board.txt 相符，均为 LVCMOS33。没有实板修订号或电压测量。[例外](reports/revision/exceptions.rpt)仅包括来自 btnC 和去往 LED 的假路径。[扩展时序报告第 91、100 行](reports/revision/coverage.rpt)列出未设输入延迟的 btnC 和未设输出延迟的 14 个有效 LED 输出，另两路 led[12] 和 led[13] 为常低。内部未约束端点为 0 不能消除这些外部例外。

每次实际运行都验证原始 golden4096.hex 与暂存 golden4096.mem 的字节一致。首字 200004000 的高 16 位样本为 16384，低 19 位加权和为 16384。[审计脚本](audit.py)对每个有符号样本重新卷积。它还从[原件](reports/inspect/bram.txt)和[修订](reports/revision/bram.txt)布线后各 4 个物理 RAM 的 INIT_00 至 INIT_7F 和 INITP_00 至 INITP_0F 还原数据。每个 RAM 地址提供 8 个数据位和 1 个附加位，合为 36 位，最上方补零。两版 4,096 个地址都与原件一致。这是对布局布线后初始参数的检查，未从硬件回读。

[位流摘要](reports/results.json)记录每份位流 2,192,118 字节。两次原件位流从同步字 AA995566 的零基偏移 154 到末尾逐字节相同，修订版不同。文件头不同，整文件摘要也有差别。离线包仅带摘要和文本报告，不分发位流或专有工具。控制台、工具日志和报告按行保留，机器名与本地路径已替换，换行统一为 LF。

## 剩余诊断

三次构建都保留了 7 条综合警告。Synth 8-589 两次，BIST 第 44、53 行的四态不等在综合时变为逻辑不等，数字仿真的 X 注错结果不能直接解释为硬件 X 检测能力。Synth 8-3917 四次，来自两路常低 LED 在不同阶段重复报告。Synth 8-7080 一次，未达到并行综合门限。Icarus 的未显式指定时间单位提示也保留在两份仿真日志中，测试台指定 1 ns / 1 ps，相关 RTL 只使用时钟沿。

每次 Windows 控制台都在综合期间出现两次 “The system cannot find the path specified.”。独立 TEMP、TMP 和工作副本均能复现。对应的 Vivado 工具日志中没出现这行文字，原因未定。ROM 载入、位流落盘和报告各自另有正向证据。未见 Vivado 的 ERROR 或 CRITICAL WARNING。请保留这个环境限制。

## 复建三份证据

在已配置 Vivado 2023.2 的 Windows 终端进入此目录。各次使用空目录，构建子进程限制为两个逻辑 CPU，只有子进程缺失 PROCESSOR_ARCHITECTURE 时才补 AMD64。以下三个命令依次执行两份数字仿真、三次独立实现和原始文本取证。最后两个命令中的目录名改用控制台实际打印的 RUN 名字。以 comparison 命名的目录要求事先不存在。

```text
python -B simulate.py --keep
python -B build.py all
python -B archive.py original-... inspect-... revision-... tb-...
python -B audit.py comparison
```

也可以分别运行 `build.py original`、`build.py inspect` 或 `build.py revision`。归档检查固定了本次工具版本和一组结构指标。重建结果改变时，先审查差异，不要把新的工具报告当成旧证据覆盖。包含 18 种损坏样本的验收会重新计算每个被改文件的单项摘要，核实缺阶段、截断 DRC、错误引脚、遗漏的复位、变异参考值或 ROM 数据仍会被内容检查拒绝。
