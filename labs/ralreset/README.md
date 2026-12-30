# 寄存器复位实验

三个课堂微实验使用 XSim 2023.2 自带的 UVM 1.2。前两题只操作寄存器模型，第三题同时仿真一个 8 位同步复位寄存器。三题均独立成文件，不计入开源项目数量。以下寄存器数据均为十六进制，数值对按期望值 / 镜像值排列，第三题的 model_only 按镜像值 / 硬件 q 排列。

## 运行和读日志

在仓库根目录使用 Python 3.10 或更高版本，无第三方 Python 依赖。重新仿真需要在 PATH 中找到 Vivado 的 xvlog、xelab、xsim。

```text
python labs/ralreset/run.py reset-kinds
python labs/ralreset/run.py reset-fields
python labs/ralreset/run.py reset-check
python labs/ralreset/run.py all
python labs/ralreset/audit.py
```

每题编译一次，运行两次。先执行正常场景，再通过 FAULT 参数注入一个已知错误。脚本在两次运行都符合预期时输出 `PASS <id>`。单个正常场景必须没有 UVM 警告、错误和致命报告。故障场景必须恰好有一条指定的 UVM_ERROR，且数据和检查过程必须吻合。编译失败、仿真提前退出或不相关的报错都不能使负例通过。

| 预测题 | 正常运行 | 只改变一个条件的负例 |
| --- | --- | --- |
| [reset-kinds](src/reset-kinds.sv) | [SOFT 后 34 / 34](logs/reset-kinds.log) | [漏配 SOFT 后 AB / 9A](logs/reset-kinds-fault.log) |
| [reset-fields](src/reset-fields.sv) | [高位保留，结果 B3 / A3](logs/reset-fields.log) | [误配高位复位后 73 / 73](logs/reset-fields-fault.log) |
| [reset-check](src/reset-check.sv) | [实际读回 3C，比较通过](logs/reset-check.log) | [实际读回 3D，UVM 报失配](logs/reset-check-fault.log) |

`audit.py` 可离线核验六份存档，也可以在命令末尾加题目 ID。脚本检查源文件摘要、命令与参数、UVM 版本和测试名、每个中间观测点、正常结束以及 UVM 报告。重新仿真的最新日志放在 `.build/`。要更新存档，在运行命令末尾加 `--record`，例如 `python labs/ralreset/run.py reset-kinds --record`。

## 1. 配置复位值和执行复位

跟读 [uvm_reg_field.svh](../../content/uvm/core/src/reg/uvm_reg_field.svh) 第 444–472、1320–1381 行。configure 的 reset 参数只有在 has_reset 为 1 时才写入 HARD 表项。set_reset(34, "SOFT") 另添一个名字。调用 reset() 才会使用默认的 HARD 复位值 12。

1. predict(9A) 模拟一次已观察到的更新。接着 set(AB) 计划一次写入，得到 AB / 9A。两步都没有总线访问。
2. 查看 HARD 行的 has_soft 和 BEFORE 行的 soft_get_reset。正常时分别为 1 和 34。漏配 SOFT 时分别为 0 和 AB，后者是当前期望值的回退结果。
3. 调用 reset("SOFT")。有表项时两者都变成 34。没有时字段直接返回，原有差异保留。SOFT 在这里是模型约定的名称，具体硬件如何软复位仍需看设计规格。

## 2. 一个寄存器里只有部分字段会复位

跟读 [uvm_reg.svh](../../content/uvm/core/src/reg/uvm_reg.svh) 第 1708–1752 行。寄存器将 reset 逐字段转发。寄存器的 has_reset() 只要有一个字段配置了复位值就能返回 1，所以还需要查询 hi 和 lo。

低四位复位到 3。正常场景保留高四位，期望值从 B6 变为 B3，镜像从 A5 变为 A3。高四位仍不同，该非易变 RW 寄存器的 needs_update() 为 1。负例打开了高四位的 has_reset，参数 7 生效，两者都变成 73。模型保留高四位不代表实际硬件一定保留这些位，本题没有实例化硬件。

## 3. 模型、复位引脚和真实读回

先看 [reset-check.sv](src/reset-check.sv) 的 ctrl_dut 和 check_test。输入在时钟下降沿改变，寄存器在上升沿更新，等到下一个下降沿再观察，避免在同一边沿与非阻塞赋值竞争。

1. 将实际寄存器写入 A5，再用 predict 同步模型。只执行 model.reset()，日志 MODEL_ONLY 显示镜像已为 3C，硬件 q 还是 A5。
2. 驱动低有效复位引脚，经过一个有效上升沿，q 才变为 3C。负例的硬件复位逻辑故意把最低位变成 1，q 为 3D。
3. 查看 BACKDOOR 一行。ctrl_reg 覆盖了虚任务 backdoor_read，直接采样 DUT 输出 q，检查未知位后返回实际数据。这个课堂后门不经过总线，不依赖 DPI 路径查找。
4. 跟读 [uvm_reg.svh](../../content/uvm/core/src/reg/uvm_reg.svh) 第 2776–2800、2885–2905 行。mirror(UVM_CHECK) 先保存镜像，再读回并比较。故障时访问状态仍为 UVM_IS_OK，读后镜像已更新到 3D，模型仍会对照读前的 3C 报错。只看最后的镜像会漏掉故障。

延伸阅读 [uvm_reg_hw_reset_seq.svh](../../content/uvm/core/src/reg/sequences/uvm_reg_hw_reset_seq.svh) 第 94–97、155、184–196 行。内置序列的 reset_blk 默认任务体为空，需要环境实际完成硬件复位。该序列按映射走前门。本题为了展示模型和硬件分离，手动控制复位并只读一次后门，没有运行内置序列。

## 版本和告警

上述精读行号对应平台固定的 Accellera 2020.3.1 源码。实际运行采用 XSim 的 UVM 1.2，具体实现和行号有所差异。XSim 在展开其预编译 UVM 库时给出 XSIM 43-4468，指出过宽的 randc 会按 rand 处理。三题没有进行随机化。核验只放行这一条已知库警告，其他工具警告或 UVM 警告都会阻止通过。
