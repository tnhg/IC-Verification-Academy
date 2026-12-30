# APB I²S 的 IRQ_EN 逐位检查

在 IRQ_EN 的第 2 位故意放入一个写不进 1 的故障。先预测五种设置会让 UVM 报几次错，再用最后一次独立读回验证。**序列没有报错时，先数它实际测了几位。**

## 先看五组证据

按位号从 0 起算。下表只统计 `source=BASH` 的完整 APB 传输，十六进制列省略前导零。每组结束后都另外直接写 4、读一次。只有 preload 在序列前另有一写一读。

| 模式 | RTL | 逐位测试设置 | 写 / 读 | 所有写值按位或 | UVM_ERROR | 直接读回，预期 04 |
| --- | --- | --- | ---: | --- | ---: | --- |
| [normal](logs/normal.log) | 原件 | 六位全测 | 12 / 12 | 3F | 0 | 04，匹配 |
| [stuck](logs/stuck.log) | bit 2 卡零 | 六位全测 | 12 / 12 | 3F | 2 | 00，检出 |
| [masked](logs/masked.log) | bit 2 卡零 | 跳过 bit 2 | 10 / 10 | 3B | 0 | 00，检出 |
| [preload](logs/preload.log) | 原件 | 预置 04，跳过 bit 2 | 10 / 10 | 3F | 0 | 04，匹配 |
| [resource](logs/resource.log) | bit 2 卡零 | 注册值为 0 的排除资源 | 0 / 0 | 00 | 0 | 00，检出 |

1. 比较 normal 第 125–128 行和 stuck 第 126–131 行。两组都从 0 开始。原件先写 4、读 4，再写 0、读 0。卡零组在第 9 与第 11 笔都写 4，第 10 与第 12 笔都读 0。这里启用自动预测，每次读回 0 后模型的期望值回到 0，下轮又从 0 翻转 bit 2。读完成沿为 365、425 ns，驱动在接下来的下降沿返回，UVM 报错时刻为 370000、430000 ps。同一处故障能产生两次报错。
2. 查看 masked 第 126 行。第 9 笔已转去写 08。再看 preload 第 115–122 行，先让硬件和模型都变成 04，随后写 05、读 05、写 04、读 04。跳过检查的 bit 2 始终随整字写出。即使写值按位或达到 3F，bit 2 仍未被翻转。
3. 查看 resource 第 116–120 行。序列开始与结束之间没有总线操作。名称为 `NO_REG_BIT_BASH_TEST` 的资源已存在，值即使为 0 也会跳过整个寄存器。末尾的两次 APB 传输都来自独立检查。

## 如何复验

在仓库根目录执行。前两条只须 Python 3 和已收录的 APB I²S 源文件。后两条还需要把 Vivado 2023.2 的 `bin` 放入 PATH。

```text
python labs/bashlab/audit.py
python labs/bashlab/test_evidence.py
python labs/bashlab/run.py all
python labs/bashlab/run.py stuck
```

单跑可选 normal、stuck、masked、preload、resource。全跑按 RTL 版本分两次编译，依次运行原件两组和故障三组。新结果写入 `.runs/<模式>.log`。构建在独立临时目录中进行，结束时释放快照。既有 `logs/` 不会被覆盖。

`PASS` 表示实验轨迹符合对应预期。stuck 必须保留两条逐位检查错误，masked 和 resource 必须保留零条，三组都必须在直接读回中得到 `match=0`。五次 XSim 都以 0 退出，退出码不能代替这些检查。直接检查使用同一个 APB 驱动任务，绕开寄存器模型，独立预期为 4。它在日志中给出比较结果，由 Python 断言，不增加 UVM 错误计数。

- [fixture.sv](fixture.sv) 第 27–51 行在 APB 完成沿观测访问并驱动总线，第 53–99 行连接 UVM 适配器和驱动，第 101–131 行建模，第 141–161 行设置资源、自动预测和比较开关，第 163–198 行执行预置、逐位测试和直接检查。低六位各是**独立的 1 位 RW 字段**，高 26 位显式建为一个 RO 字段并设为 UVM_NO_CHECK。masked 和 preload 只额外对 enable_2 设 UVM_NO_CHECK。这个标记控制序列的选位和比较，APB 写选通始终是 4'hF。
- [checks.py](checks.py) 核实 11 份 RTL 和测试台指纹。仅在临时副本中给 IRQ_EN 写入数据加上与 6'h3B 的按位与，模拟 bit 2 写入恒零。逐笔模型独立计算引脚时刻、操作、地址、选通、数据、期望值、原始报错及汇总，合计 44 对逐位访问、1 对预置、5 对直接访问，共 100 笔。
- [audit.py](audit.py) 还核对 [原始归档摘要](evidence.json) 和两份构建记录。[test_evidence.py](test_evidence.py) 绕过摘要，直接向语义校验器提交 317 份错配、缺行、重复或篡改的证据。
- 实跑工具是 Windows Vivado Simulator 2023.2 与预编译 UVM 1.2，固定仿真种子 1，精度 1 ps。日志省略本机临时路径和工具绝对路径，统一 LF。保留库内 RANDC 降为 RAND 的 43-4468 警告，以及组件命名检查需 DPI 的提示。本例无随机化操作，也不依赖该命名检查。验收固定本版日志格式。

## 代码范围

课堂实验复用 [Arvern-Silicon 原件](https://github.com/Arvern-Silicon/arvern-ips/blob/6ec96869c094f97edbe229ecf536540741a1a7c3/apb_i2s/rtl/verilog/apb_i2s.v#L370-L373)，以 [本地清单](../apbi2s/source.json) 固定提交和 BSD-3-Clause RTL。IRQ_EN 的字节地址为 0x14，实际由低字节写使能更新六位，[读路径](https://github.com/Arvern-Silicon/arvern-ips/blob/6ec96869c094f97edbe229ecf536540741a1a7c3/apb_i2s/rtl/verilog/apb_i2s.v#L604) 将其余位补零。本例使用默认收发配置，保持引擎关闭，只验证一个寄存器的前门行为，不覆盖串行数据流、中断产生或其他寄存器。故障为教学注入。

对照阅读 Accellera UVM 2020.3.1 的 [资源排除](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/sequences/uvm_reg_bit_bash_seq.svh#L97-L103)、[字段掩码与跳过规则](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/sequences/uvm_reg_bit_bash_seq.svh#L123-L167) 和 [重复翻转与整字读写](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/sequences/uvm_reg_bit_bash_seq.svh#L183-L210)。这里精读的是 `uvm_reg_single_bit_bash_seq`。实跑使用 XSim 自带的 UVM 1.2，报错行号属于其合并包，未据此声称运行了 2020.3.1。
