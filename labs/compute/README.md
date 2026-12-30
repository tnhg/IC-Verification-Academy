# RV32I 单周期 CPU 逐条对比（教学修订版）

项目来自 Tomer Harari 的 [rv32i-core 固定提交](https://github.com/Tomer-Harari/rv32i-core/tree/bde2b790bb6c4c7e750dbd729a6f4361f9a8a3e1)，附原作者的 [MIT 许可](vendor/rv32i/LICENSE)。本地保存 [13 份固定源码与测试配置](source.json)，涵盖完整 RTL、两遍汇编器、指令集模拟器、随机程序生成器、ROM、cocotb 测试、CI 配置和使用说明。下载的 [ZIP](https://codeload.github.com/Tomer-Harari/rv32i-core/zip/bde2b790bb6c4c7e750dbd729a6f4361f9a8a3e1) 及每份文件都有 SHA-256 记录。图片、综合脚本与上游时序报告未收录。

**教学副本修正了复位期间的误写。** 原版通过作者的完整仿真矩阵。额外将一条存储指令放在入口后，观察到复位还未释放时数据 RAM 就被改写。平台只在每轮临时副本中修正，并另存对照日志。

## 复跑

在工作区根目录的 PowerShell 执行。当前工作区已备好运行环境。

```powershell
python labs/compute/run.py rv32i
python labs/compute/run.py rv32i --upstream
python labs/compute/run.py rv32i --fault
python labs/compute/audit.py
```

| 入口 | 实际动作 | 成功标志 |
|---|---|---|
| 默认 | 修订版静态检查、ROM 再生成校验、上游 4×3 个测试与补充 3 个用例 | [15 项通过](logs/rv32i.log) |
| `--upstream` | 保留原始复位逻辑，重跑同一份上游矩阵，独立观察入口为 SW 时的写入 | [OBSERVED](logs/rv32i.upstream.log) 表示复现了问题 |
| `--fault` | 将修订副本中的算术右移换成逻辑右移，运行一段手写机器码 | [DETECTED](logs/rv32i.fault.log) 表示准确抓到预定错误 |
| `audit.py` | 无需仿真器，核对固定文件、[证据摘要](evidence.json)、XML 结果、指令计数、复位前后差异和注错位置 | OK rv32i |

每轮使用独立临时目录。最新运行日志放在 `labs/compute/.runs/`，保留已归档的 `logs/`。上游对照、静态检查、ROM 比较、负例均不重复计入 15 项。

新检出的仓库需要 WSL Ubuntu-20.04 x86-64，带 Python 3、curl、dpkg-deb 和 [共享运行环境的前置依赖](../newrtl/README.md)。第一条命令只需在共享工具链尚未准备好时执行。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
wsl.exe -d Ubuntu-20.04 -e bash labs/compute/setup.sh
```

本实验只读使用 `labs/newrtl/.runtime` 的 Icarus 12.0、Python 3.11.13、cocotb 2.0.1。[安装脚本](setup.sh) 校验 [Verilator 4.038 的 Debian SHA-256](https://packages.debian.org/bullseye/amd64/verilator/download) 后只在本实验目录内解包。上游 CI 使用 Python 3.12，本机的运行日志已记录实测版本。未更改系统工具和其它项目的运行环境。

## 怎么查一条指令

先看 [汇编器](vendor/rv32i/model/asm.py) 的 fibonacci。12 个机器字包含一段循环，执行时会提交 67 条指令。结果 x10 和地址 0x100 的数据都是 55。每次提交时，[监视器](vendor/rv32i/tb/test_core.py) 从硬件采集 9 个字段，和 [Python 指令集模拟器](vendor/rv32i/model/rv32i_model.py) 的记录按顺序比较。

| 观察点 | 需要核对的字段 |
|---|---|
| 执行位置 | PC 及 32 位机器码 |
| 寄存器写回 | 写使能、目标寄存器号、写回值 |
| 数据 RAM 写入 | 写使能、字对齐地址、字节掩码、复制到各通道的数据 |

禁用的写口先检查使能，再把无意义的附属字段归零。停机后还要对比 32 个寄存器和全部 1024 个数据存储字。每个程序运行上限为 20000 拍。

### 本机实测的提交条数

| TB_SEED | Fibonacci | 冒泡排序 | 受约束随机程序 |
|---:|---:|---:|---:|
| 0 | 67 | 531 | 401 |
| 7 | 67 | 533 | 403 |
| 42 | 67 | 521 | 414 |
| 1234 | 67 | 517 | 409 |

12 次上游测试合计比较 3997 条记录。每次排序用 12 个初始值，交换次数与输入有关。四个随机程序都包含 451 个机器字。控制转移会跳过一些指令，因此实际提交条数更少。Fibonacci 的输入始终相同，四次执行不代表四种不同的 Fibonacci 激励。

## 三个独立补充测试

[directed.sv](directed.sv) 使用手工编码的指令和手工计算的期望值，不依赖上游编码器和指令集模型。时钟上升沿采集即将提交的记录，下降沿复查寄存器和内存。每段程序以 ECALL 结束，随后继续检查三个停机周期。

1. **算术右移与零寄存器。** 将 −8 写入 x1。右移两位后，SRAI 应得 0xfffffffe，SRLI 应得 0x3ffffffe。写 x0 的指令不能使能写口，后续读 x0 仍须得到 0。`--fault` 刻意将 `sa >>> shamt` 改为 `sa >> shamt`。只有仿真器报出 PC 0x04、目标 x2、确切预期值和实测值，并返回约定的失败状态，才视为成功捕获。
2. **字节和半字。** 先将第 0 个字初始化为 0x12345678。向字节地址 1 写 0x80 时，对齐地址为 0，写掩码为 0010，结果为 0x12348078。向地址 2 写半字 0xff80，掩码为 1100，结果为 0xff808078。分别核对带符号和无符号读出、整字读出及相邻字保持不变。
3. **复位期间禁止写入。** 首条指令为 `sw x0,0(x0)`，RAM 初值为 0x12345678。原版在 `retire_valid=0` 时出现 `dmem_we=1`，RAM 提前清零。修订版把 `rst_n` 加入 `dmem_we` 和 `wb_en` 条件。复位期间 RAM 保持初值，释放后首条指令正常写零。若只在停机后查看 RAM，两版的最终结果相同。

## 源码适配与范围

- 上游 CI 的 4 组种子、测试顺序、断言、随机生成规则、模型和比较字段保持原样。启动器先按 `--lint-only -Wall --top-module rv32i_soc` 检查设计，再以 Icarus 仿真。
- 两版都在临时目录内把 cocotb 旧参数 `verilog_sources` 改成 `sources`，在原有比对之后加一条计数日志。上游的 12 个 ROM 字先用原始生成器重建并逐字节比对。仿真时其余 1012 个字用 ECALL 补齐，与测试台加载策略一致，避免 `$readmemh` 读取不足。
- Icarus 12 对 `always_comb` 中位选的敏感列表会给出兼容提示。临时副本仅将 `load_v` 那个有完整 default 分支的组合块改为 `always @*`。这两种写法在时间零的触发规则有差别，本实验在复位及输入稳定后采样。上游原始文件未经任何适配也已独立跑过全部四组种子，三个测试均通过。
- 适用范围是本项目实现的单周期整数指令子集、对齐访存和各 4 KiB 的指令与数据存储器。寄存器和 RAM 由测试台初始化，复位条件修订只控制写使能。FENCE 当作空操作，ECALL 触发停机。未验证异常、特权态、非对齐访问、非法指令、物理时序或标准完整性。随机程序的寄存器和控制流有约束，不能由这 3997 次提交推断完整指令覆盖率。
