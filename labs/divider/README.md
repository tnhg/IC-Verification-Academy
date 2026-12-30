# 逐拍验证恢复余数除法器

来自 N Deekshitha 的 [Sequential-Restoring-Divider 固定提交](https://github.com/NDeekshitha25/Sequential-Restoring-Divider/tree/6f6ba7d734315738e32ba3e8538aa9f8c6c3bdea)。[MIT 许可证](vendor/divider/LICENSE)、README、SystemVerilog 模块、cocotb 测试四份上游文件均原样保留。[源码清单](source.json) 含 [固定版本 ZIP](https://codeload.github.com/NDeekshitha25/Sequential-Restoring-Divider/zip/6f6ba7d734315738e32ba3e8538aa9f8c6c3bdea) 与每份文件的 SHA-256。

## 从一笔运算开始

13 的四位二进制写作 1101。空闲时使 `i_start` 在上升沿为 1，硬件锁存 13 和 3。以下记录将锁存后的第一次迭代编号为 1。每次迭代将余数左移一位，接上被除数的下一位，得到试算值。试算值大于或等于除数时执行减法，给商的低位填入 1。否则保留试算值，给商填入 0。

| 迭代 | 接入位 | 试算值 | 商 | 余数 | done |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 1 | 0 | 1 | 0 |
| 2 | 1 | 3 | 1 | 0 | 0 |
| 3 | 0 | 0 | 2 | 0 | 0 |
| 4 | 1 | 1 | 4 | 1 | 1 |

第二拍是本课的关键。如果把比较器的 `>=` 换成 `>`，恰好相等时就不会减去 3。此时商仍为 0、余数为 3。[故障日志](logs/divider.fault.log) 在这一拍记录首个偏差。[探针](probes.sv) 观察中间结果用于定位问题，外部使用方只在 `o_done` 有效时取走最终结果。

## 复跑

在项目根目录打开 PowerShell。已配置的工作区直接执行以下命令。

```powershell
python labs/divider/run.py divider
python labs/divider/run.py divider --upstream
python labs/divider/run.py divider --fault
python labs/divider/audit.py
```

默认入口对教学副本做 3 个位宽的 Verilator 静态检查，再跑完整的 6 项仿真。`--upstream` 使用未经编辑的上游 RTL 和测试，重跑同样的功能检查。`--fault` 只注入比较器错误，核对准确的首个差异、时钟位置和仿真退出码。三次运行各自创建独立的临时目录，最新日志放在 `.runs/`，不会覆盖[正常归档](logs/divider.log)、[原始 RTL 归档](logs/divider.upstream.log)和[注错归档](logs/divider.fault.log)。离线审计会核对[证据摘要](evidence.json)、完整源码、XML、三组输入数量、四拍结果和负例。

新检出的工作区先按 [RTL 实验](../rtl/README.md)、[矩阵实验](../newrtl/README.md) 和 [CPU 实验](../compute/README.md) 准备共享工具。已经准备好的工具不必重装。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/rtl/setup.sh
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
wsl.exe -d Ubuntu-20.04 -e bash labs/compute/setup.sh
```

本实验在 Ubuntu-20.04 的 WSL 环境下，只读使用 Icarus 12.0、cocotb 1.9.2、Python 3.8 和 Verilator 4.038。上游未提供 Makefile 或仿真启动器。[本地脚本](run.py) 通过 VPI 启动原始 cocotb 用例，为缺少时间单位的源文件设置 1 ns / 1 ps 时间尺度，并使用上游的 DISABLE_WAVES 开关关闭 VCD 写入。

## 六项测试分别证明了什么

| 数量 | 检查点 | 通过条件 |
|---|---|---|
| 1 | 上游 cocotb 4 位穷举 | 16 种被除数 × 15 种非零除数，对比 Python 的整除和取余。 |
| 3 | 平台独立穷举 | 2、4、8 位分别检查 12、240、65280 对。商 × 除数 + 余数 必须等于被除数，且无符号余数严格小于除数。每一笔都要在规定的迭代次数后得到单拍完成脉冲。 |
| 1 | 工作中再次请求 | 运算第二拍修改输入并给出一次启动脉冲，已锁存的 13 ÷ 3 不受影响。逐拍核对商、余数、倒计数和完成标志。 |
| 1 | 异步复位中止 | 运算中途拉低复位，在下一个时钟上升沿前确认工作寄存器清零。等待 5 拍无旧结果，然后重新发起 15 ÷ 4，得到商 3、余数 3。 |

平台独立穷举合计 65532 对，4 位输入同上游重复。原版对照、静态检查和负例都单列，不重复累加。独立检查不直接使用除法和取余，因而也能暴露“乘加等式成立，但余数还能继续减”的错误。

## 适配与限制

- 原版在两个赋值中隐式缩小位宽。Verilator 对它们给出 WIDTH 诊断。教学副本对计数器取能容纳 D_WIDTH 的低位，对减法结果显式保留 D_WIDTH 位，没有屏蔽静态检查。对于合法除数，减法前的试算值最多为 2 × 除数 − 1，减法后一定小于除数，所以保留 D_WIDTH 位足够。
- 上游 `always_comb` 使用固定切片，Icarus 12 会将相关向量全部纳入敏感列表，并给出编译提示。原版日志保留全部提示。默认仿真仅在临时副本把该组合块换成 `always @*`，其时间零触发规则有所不同。本实验在输入和复位已建立后采样。默认模式没有编译告警，两个版本的 6 项功能检查结果相同。
- 只验证 2、4、8 位无符号非零除数。没有验证其他位宽的参数合法性，尤其不能直接以 1 位实例化含 D_WIDTH−2 的切片。除零、带符号运算、连续拉高启动信号、任意复位时刻和物理时序不在本次覆盖范围内。
- 这里的“忙态忽略”是对当前状态机实现的验证。模块没有输入就绪信号，未规定请求排队机制。上游 README 对状态转移采用简写，源代码实际在本拍 `count_q==1` 时决定下一拍进入 DONE，进入 DONE 后计数器值为 0。
