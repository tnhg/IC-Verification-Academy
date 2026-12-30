# SECDED 存储器 · 数据读对了，状态也对吗

[固定提交 50b2515](https://github.com/vrctsssundaram/32-bit-secded-memory/tree/50b25152d3637c457724ac10c448110c8304478a) · [MIT 许可](vendor/secded/LICENSE) · [全部 12 份原件和 SHA-256](source.json) · [上游设计说明](vendor/secded/docs/DESIGN.md)

SECDED 表示单比特纠错、双比特检出。这个存储器把每个 32 位数据字保存为 39 位。读取时，输出数据和两个状态位都要检查，只有 `rd_valid=1` 才有新的读结果。

## 先做一次读回

在回放的位图中选地址 3，先清零翻转，再点第 0 位和第 1 位。每一步来自单独写入后的实测，允许选 0、1 或 2 位。关闭一位可退回单错。原数据 `A5A51234` 在双错时读出 `A5A51237`，`rd_uncorrectable=1`。这份 RTL 把损坏的数据位原样送出，使用方必须先看错误标志。两个校验位出错时，数据甚至可能完全没变。

短测另起一场仿真，只访问地址 3，允许错误累积。第 4、5 拍连续两次读到同一个被纠正的数据字，原始存储仍带错。第 6 拍再翻一位，第 7 拍才看到双错。复位清除读口状态，未清空存储，见第 15、16 拍。所有拍号从 0 起算。

## 运行

在平台根目录运行。Windows 使用 WSL Ubuntu-20.04 x86_64，Linux 可用同等环境。实测 Python 3.8、GNU Make、Icarus Verilog 12.0、Yosys 0.52。无需全局安装。第一条是纯 Python 离线审计，正常与负例重跑需已有工具缓存。

```powershell
python -B labs/secded/audit.py
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/apbtimer/extras.py
python labs/secded/run.py secded
python labs/secded/run.py secded --fault
```

- 首次准备时用[共享安装器](../newrtl/setup.sh)准备私有 Icarus 缓存。Linux 使用 `bash labs/newrtl/setup.sh`。再用 [extras.py](../apbtimer/extras.py) 下载并校验[八个固定 Debian 包](../apbtimer/packages.json)。需要网络、curl、tar、dpkg-deb、libreadline.so.8、libzstd.so.1 和可执行的 /tmp。已备好缓存时可跳过第 2、3 行。
- 每次在独立 WSL /tmp 目录复制源码并从头编译，正常组解出临时 Yosys 和 ABC。仅负例改动临时副本的第 75 行。Windows 和 Linux 复跑都只写 `.runs/`，不覆盖 `logs/` 的首次归档。离线审计需同一平台目录内的 packages.json，无需下载包、模拟器或网络。
- `make test` 和 `make synth` 为上游全部 Makefile 目标。两份上游 CI 的编译/检查命令也与之对应，综合目标额外用 `-l` 落盘。本地实测针对上述提交，上游 [RESULTS.md](vendor/secded/docs/RESULTS.md) 记载的是另一提交。

## 怎样核对结果

| 记录 | 实际范围 |
|---|---|
| [secded.log](logs/secded.log) | 未修改的测试台在 280 ns 结束，1 次自检包括 5 组读回。额外跑独立扫位和 20 拍短测。 |
| [synthesis.log](logs/synthesis.log) | `make synth` 的完整 Yosys 输出。两次 CHECK 均为 0 问题，通用单元共 3,537 个。 |
| [sweep.log](logs/sweep.log) | [独立扫描](sweep.sv) 实测 16 地址 × (1 个干净字 + 39 种单错 + 741 种双错)，共 12,496 行。每行依次为地址、翻转掩码、内部原码字、输出数据、有效位、纠正位、不可纠正位。前四列为十六进制。 |
| [secded.fault.log](logs/secded.fault.log) | 临时删掉仅总校验位出错时的纠正标志。上游第 5 组在 276 ns 报错，make 返回 2。独立 [timeline.sv](timeline.sv) 第 13 拍在 146 ns 首次报错，vvp 返回 1。 |

[SRAM](vendor/secded/rtl/secded_sram.sv) 的物理位 0–31 保存数据，32–37 保存六个分组校验，38 保存总校验。计算分组时用逻辑位置 1–38，分组校验占 1、2、4、8、16、32。其余位置依次分配给数据位，物理位 0 在逻辑位置 3。总校验只参与整体奇偶计算。例子中单独翻转物理位 38，六位综合征为零，总奇偶检查失败，`rd_corrected` 仍需为 1。

[模型](model.py) 用物理位到逻辑位置的查表法构造干净码字，再按已知翻转位置数量独立判定。SV 检查器用外部引脚判错，`raw` 是另行抓取的层级探针。Python 复算每一行的原码字、综合征、总奇偶、返回数据与标志，核对三种分类。关闭故障注入的另一个实例接收完全相同的 12,496 组激励，逐次确认无影响。末尾再一次写满 16 个地址并倒序读回，检查地址相互覆盖。扫描不计入上游正例数。

[验收逻辑](checks.py) 要求命令、退出码、原测试错误位置和短测触发点一一相符。综合报告只归一化两处临时目录再核对 SHA-256，归档文件另按原始字节签章。新警告、漏行、偏移一拍或异常退出均不会计为通过。

## 边界与工具诊断

- Icarus 提示 RTL 模块未声明时间单位。此模块没有延时语句，三个测试台均明确使用 1 ns / 1 ps。独立测试在下降沿驱动，在上升沿后 1 ns 采样，保留诊断原文。
- 默认综合 `FAULT_INJECTION=0`。Yosys 明示将 memory 展开为寄存器，16 × 39 = 624 个存储使能触发器。通用综合不代表 SRAM 硬宏、面积或时序达标。
- 符合上游约定，先写后读，同址读写和注错串行进行。不承诺同址碰撞时的值。覆盖固定地址宽度 4，每个地址一个确定的 32 位字，穷举该字的零、一、二位翻转。没有穷举所有数据，也没有验证三位及以上翻转、物理存储失效或自动回写修复。
