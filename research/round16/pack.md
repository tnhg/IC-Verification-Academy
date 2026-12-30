# 同一条 12 位写命令，为什么不能拿数组长度当时钟数

在 [SPI 项目](../../labs/uvm/spi/TB/spi/spi_driver.sv#L30-L47) 里，主机先发一个方向位，接着发三位地址和八位数据。方向与对象的 write 标志相反。写命令的首位为 0，地址和数据各自高位先发。原驱动器直接索引引脚。课堂另写了[打包与移位夹具](../../labs/packlab/src/fixture.sv)，用相同的字段布局考察软件编码和实际引脚是否一致。

## 实跑环境和覆盖范围

Windows，Vivado XSim 2023.2，SW Build 4029153。编译和展开使用 `-L uvm`，仿真种子为 1。随工具提供的预编译库版本为 UVM 1.2，可核对 [AMD UG900 2023.2](https://docs.amd.com/r/2023.2-English/ug900-vivado-logic-simulation/Universal-Verification-Methodology-Support)。三组均重建两次，最后一次保留六份归档。每个受控故障只产生一次 PACK_CHECK 错误。逐拍检查覆盖写命令的 MOSI，与原 SPI 项目的完整功能回归分开统计。

|检查|故障组直接证据|若只核对一个结果会漏掉什么|
|---|---|---|
|字段内部位序|[pck-order](../../labs/packlab/logs/pck-order-fault.log) 在 25 ns 首次偏离，地址 3 和数据 96 的期望命令 396 被送成 669|同一策略往返解包仍返回地址 3、数据 96|
|有效长度|[pck-align](../../labs/packlab/logs/pck-align-fault.log) 第 13 个上升沿在 135 ns 出现，16 个沿结束后前 12 位是 001，末 12 位是 010|解包只读前 12 位，最后的四个多余时钟可被忽略|
|解码边界|[pck-swap](../../labs/packlab/logs/pck-swap-fault.log) 在线上正确发送 2A7，接收端却得到地址 7 和数据 54|采样 12 次，解包恰好消费 12 位，均不足以说明字段正确|

## 1.2 的 12 位与两个字节

核对 [Accellera 发布页](https://www.accellera.org/downloads/standards/uvm) 的 [UVM 1.2 原始源码包](https://www.accellera.org/images/downloads/standards/uvm/uvm-1.2.tar.gz)。源文件行号对应包内 `uvm-1.2/src/base/`。这是公开参考实现的源代码核查，实测来自上述工具的预编译库。

1. `uvm_object.svh` 第 1145–1163、1179–1184 行依次重置策略、处理字段自动化、运行 do_pack 并导出字节，返回打包位数。本例没有自动打包字段，仅手写 1、3、8 位。
2. `uvm_packer.svh` 第 695–702 行根据 big_endian 决定一个字段内部的存储次序。第 908–918 行反向解释。若两端都改用低位优先，往返可能完全相同，但外部接收端不一定接受这个次序。
3. 同文件第 484–500 行按 `(12 + 7) / 8` 做整数除法，分配两个字节。高位优先时，命令 001 存成 00 和 10。有效载荷是首字节全部八位及末字节高四位。末字节低四位只是填充。

SHA-256 核验值如下。

|对象|摘要|
|---|---|
|uvm-1.2.tar.gz|`502a2e605ce552bfd9767803c7e99a053715b00f7a9c4c511c3fbfddfb30157c`|
|src/base/uvm_packer.svh|`2c802b943823e0d088bc70ec94ad49f08f2bbee46f451900353d5e926027b4f6`|
|src/base/uvm_object.svh|`6bec2dcbd646079eda99558d4608572e643b5944a697b2ebb21451c4024ddfcd`|

## 2020.3.1 的源码推演

平台精读版本锁定为 Accellera 2020.3.1，提交 78c06547a2a0a29b3dc9dcafae62b75b2ff61544。下面假设全新打包器、一个非空顶层对象、没有自动打包字段，只在 do_pack 中写 12 位。

- [uvm_object.svh 第 1068–1102 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_object.svh#L1068-L1102) 在顶层调用 flush 和 pack_object。
- [uvm_packer.svh 第 415–467 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_packer.svh#L415-L467) 为两个位置保留 64 位。[第 517–538 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_packer.svh#L517-L538) 先写四位非空标记，再执行用户操作。字段由[第 616–623 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_packer.svh#L616-L623) 从 value[0] 开始写。
- 由此推导写入位置为 80，读取位置为 64。长度计数相减为 16 位，导出位数组长度为 80，字节数组长度为 10。设备仍然只接受 12 位。迁移时要明确哪些信息只供打包器内部使用，不应把整个缓冲区直接发上总线。

## 新版兼容性试验未通过

在独立临时目录中，用 [probe.sv](version/probe.sv) 和未修改的 2020.3.1 库源码试编译，定义 UVM_NO_DPI，未加载预编译 UVM 1.2。[原始诊断](version/tool.log) 记录 xvlog 在 [uvm_sequence_base.svh 第 314 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequence_base.svh#L314) 返回 VRFC 10-900，退出码 1。没有进入展开和仿真，不计入通过数。此结果只描述当前工具和编译选项，不能推广为所有环境都无法运行该库。

如需复现该兼容性检查，从仓库根目录运行 `python research/round16/version/run.py`。脚本将新的尝试写入同目录 latest.log，若编译失败则返回非零，不覆盖归档 tool.log。正常课堂六轨的复跑和离线检查请使用 [packlab 指南](../../labs/packlab/README.md)。
