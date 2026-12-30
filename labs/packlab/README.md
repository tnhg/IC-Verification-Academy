# 写帧打包、逐位发送与解包

测试意图相同，最后的字段也相同，外部设备仍可能看到另一条命令。本练习在 XSim 上将逻辑对象打包、发送的每一位和接收端的字段分开核对。它是平台自编的课堂夹具，不另计开源项目。

## 布局来自哪里

参考本地 labs/uvm/spi/TB/spi 项目的 spi_sequence_item.sv 第 5–12 行、spi_driver.sv 第 30–47 行与 spi_monitor.sv 第 34–55 行。此设备在片选为高时工作。写操作的对象字段 write 为 1，线上方向取反为 0。地址和数据各自从最高位开始发送。原项目逐位驱动，未用本课的打包器实现传输。

|有效上升沿|线上内容|按先后顺序|
|---|---|---|
|1|写方向|0|
|2–4|地址|address[2] 到 address[0]|
|5–12|写数据|value[7] 到 value[0]|

课堂只演示写入 MOSI 的一帧。没有模拟外设内部寄存器、MISO 返回、模式切换和所有时序参数。请勿推广为所有 SPI 外设的通用帧格式。

## 自己沿着信号走一遍

1. src/fixture.sv 第 27–46 行定义 command。手写 do_pack 和 do_unpack，显式指定宽度，不额外注册同一批自动打包字段。第 94 行按接口约定直接拼出期望，不用打包器自身充当参考。
2. 第 97–109 行调用 pack 和 pack_bytes。PCK_STREAM 的 raw 把数组首位放在最高位显示。pck-align 从字节数组取位，另外两题顺序发送位数组。三个练习都保存两种表示。
3. 第一拍从 15 ns 开始，之后每 10 ns 采一位。第 3–13 行的硬件记录有效沿数和最后十二位。第 50–57 行的监视逻辑保留前十二位，逐拍记录 got 和 want。超过规定长度时用 want=-1 表示这一拍多余。
4. 撤销片选时，第 113–117 行核对沿数和两个窗口。第 118–123 行只把前十二个实测位交给 unpack，并与原始对象逐字段比较。第 127–132 行汇总。first_bad=0 只表示引脚未发现差异，解码还要看 decoded_bad。

## 两条检查分别能抓到什么

地址与沿数按十进制显示。命令、数据与窗口按十六进制显示。每组正常轨迹都是 12 拍，130 ns 结束，引脚和解包均通过。

|练习|正常帧|故障组实测|引脚检查|解包检查|
|---|---|---|---|---|
|pck-order|396|逐字段低位先行，发出 669。接收端按相同位序还原地址 3、数据 96|第 2 拍开始不符|通过|
|pck-align|001|两个字节 00 和 10，末字节高 4 位有效。多移入四个零后末窗口为 010，170 ns 结束|第 13 拍开始多采|截取前 12 位后通过|
|pck-swap|2A7|顺序读入 1、8、3 位，仍消耗 12 位。地址从 2 变 7，数据从 A7 变 54|通过|字段不符|

网页试算固定前十二个已采样位，可切换字段顺序和位序，仅用于解释结果。PCK_FRAME、PCK_DECODE 和 UVM 报告仍来自原始运行。

## 复跑

从仓库根目录执行。实跑需 Python 3 和 PATH 中的 xvlog、xelab、xsim。本次使用 Vivado 2023.2 自带 UVM 1.2，固定种子 1。最后两项只使用 Python 标准库和归档。

```text
python labs/packlab/run.py pck-order
python labs/packlab/run.py pck-align
python labs/packlab/run.py pck-swap
python labs/packlab/run.py all
python labs/packlab/audit.py
python labs/packlab/test_evidence.py
```

all 在独立临时目录编译和展开一次，依次启动六个 XSim 进程。最近一次输出保留在 .build。维护者使用 all --record 时须先验过所有轨迹，才会更新 logs 和 evidence.json。归档去除了本机工作路径。预编译库报告一条与本课定向数据无关的 XSIM 43-4468 randc 位宽警告，另有一条 DPI 组件命名检查信息。

audit.py 使用独立的 Python 位串模型计算协议位、存储字节、每一拍、移位窗口和接收字段。校验源码摘要、执行命令、时序、退出状态、报告计数及故障类型。正常组要求零条 UVM 错误，故障组只接受预定的单条 PACK_CHECK 错误。即使工具返回 0，缺少验证证据也会失败。test_evidence.py 另验证 969 个被删改、重排或混配的输入均被拒绝。

## 版本边界

课堂使用 UVM 1.2 的 big_endian 和 use_metadata。精读课对照 Accellera 2020.3.1 [写字段](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_packer.svh#L616-L623)、[输出缓冲区](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_packer.svh#L415-L469)和[解包消耗量](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_object.svh#L1158-L1184)。新版实现带有两个游标的保留区和对象标记，接口及布局均需重新确认。新版数值属于源码推演。用未修改的新版源码单独编译时，本机 xvlog 在 uvm_sequence_base.svh 第 314 行报 VRFC 10-900，未开始仿真。
