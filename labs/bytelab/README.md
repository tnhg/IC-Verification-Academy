# 一次写入，谁改了哪一个字节

本实验把一笔 16 位写入同时送往时钟驱动的 RTL 寄存器和 UVM 显式寄存器预测器。原始使能、适配后的使能、每次通知携带的写数据、当时的镜像以及沿后实际硬件值分别记录。请先推演每个字节，再看实测结果。

这是平台自编的小型验证环境，只处理一个地址上的成功写入。它与 SPI 项目共用寄存器层的思路，没有复刻 SPI 或 AXI 协议。无需修改外部项目，也不计入外部开源项目数。

## 一笔写怎样走

1. `src/fixture.sv` 第 2–13 行定义硬件。每个使能位控制一个字节，最低位控制数据的低 8 位。除第三题高字节采用写 1 翻转 W1T，其余字节都按普通 RW 处理。
2. 第 60–87 行定义模型。两个 8 位字段或一个 16 位字段从相同初值 A63C 开始。映射宽度为两个字节，地址固定为 0。模型先 reset，硬件在第一个上升沿复位，6 ns 时独立核对两者。
3. 第 134–140 行连接 observed、预测器 bus_in、预测器 reg_ap 和订阅者。第 142–157 行在下降沿准备引脚，在上升沿采样。BYT_PIN 的 old 是硬件更新前的寄存器值。每个 valid 为 1 且未复位的上升沿接收一笔。
4. 适配器第 48–57 行的 bus2reg 输出 BYT_MAP。预测器再把 16 位写数据和使能分配给字段。第 96–104 行在订阅者收到 reg_ap 通知时读取 get_mirrored_value，打印 BYT_PRED。data 是原写数据，mirror 是已经应用字段语义的预测值。
5. 第 158–164 行在上升沿后 1 ns 采集 q，执行 BYT_CHECK。当前实验每笔写应有一次预测通知且硬件值与镜像相同。任一条件失败，本笔 bad=1。两项同时失败仍然只计一笔。第 189–195 行在 check_phase 汇总成一次 BYTE_CHECK。

## 实测对照

数据是十六进制，使能是二进制。各行按硬件接受顺序列出。

|场景|引脚使能与写数据|硬件值与正常组镜像|故障组镜像|差异|
|---|---|---|---|---|
|byt-mask|10，C35A|C33C|A65A|适配器把应为 10 的使能改为 01|
|byt-field 第 1 笔|01，D452|A652|D452|整字段更新了未使能的高字节|
|byt-field 第 2 笔|10，7B89|7B52|D452|整字段从位 0 开始，最低使能位为 0，整个更新被跳过|
|byt-field 第 3 笔|11，915E|915E|915E|全写使最终值重新相同，历史错误仍有 2 笔|
|byt-repeat|11，1342|B542|先 B542，后 A642|同一笔采样被发布两次，高字节再次翻转|

网页上的四种掩码试算使用本笔沿前值，独立计算假设使能时的硬件更新。它不会修改日志，也不会把试算写成 XSim 结果。重复发布只发生在预测链路，硬件只接收一次。实际有宽寄存器拼接、多通道或其他模型更新来源的环境，需要另定期望通知数。

## 复跑与审计

从仓库根目录执行。实测环境为 Vivado 2023.2 自带的 XSim、预编译 UVM 1.2 和 Python 3。真实复跑需 PATH 中有 xvlog、xelab、xsim。最后两项只使用 Python 标准库和归档。

```text
python labs/bytelab/run.py byt-mask
python labs/bytelab/run.py byt-field
python labs/bytelab/run.py byt-repeat
python labs/bytelab/run.py all
python labs/bytelab/audit.py
python labs/bytelab/test_evidence.py
```

每次运行在 `.build` 下新建临时目录，编译、展开一次，各正常组和故障组在独立 XSim 进程里运行。种子为 1。最近的输出留在 `.build`。仅维护者需要刷新全部归档时使用 `python labs/bytelab/run.py all --record`，六次仿真均核验通过才更新日志和摘要。

`PASS <id> ... negative_control=detected` 要求正常和故障轨迹都符合预期。三个故障组分别是 1、2、1 笔检查失败，各有且只有一条 BYTE_CHECK 错误。不能仅凭 XSim 退出码 0 判定预测正确。检查器还拒绝任何看门狗超时、异常报告和不完整运行。

`audit.py` 在 Python 中独立按字节掩码计算硬件值，另按字段布局与预测次数推导镜像，并逐项核对源文件摘要、编译命令、时刻、事务内容、回调、工具退出码及 UVM 汇总。归档统一去除了工作目录和预编译库本地路径。XSim 报告一条库内 XSIM 43-4468 的 randc 位宽警告，当前激励未用随机化。组件名称检查另有一条 DPI 的信息报告。`test_evidence.py` 在内存中删改、重排和混配记录，验证会拒绝 567 份损坏输入。

## 对照源码和真实项目

中文教材与夹具由平台编写。固定精读版 Accellera 2020.3.1 可按 [寄存器层使能移位](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/uvm_reg.svh#L1637-L1665)、[字段的最低使能位判断](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/uvm_reg_field.svh#L929-L963)、[显式预测器入口](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/uvm_reg_predictor.svh#L157-L198) 查阅。实跑使用 XSim 的 UVM 1.2，源码行号只对应精读版。

岗位练习 job-byte-review 对照 `labs/uvm/spi/TB/spi/RAL/spi_ral.sv` 第 8、15–17、54、124 行和同项目 `spi_env.sv` 第 31–35 行。原 SPI 字段宽 8 位且起点为 0，适配器交出的单字节使能适合这段路径。另看 `labs/axigpio/probes.sv` 第 90–129 行的 48 组写入顺序与字节掩码组合。它验证了 AXI GPIO 设计，不能用来替代新寄存器模型的逐笔预测检查。
