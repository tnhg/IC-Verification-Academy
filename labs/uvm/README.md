# UVM 实验室

在项目根目录运行以下命令。首次学习建议先看本地日志和项目讲义，再复跑一个测试。仿真使用 Python 3.10、Windows x64、Vivado Simulator 2023.2 自带的 UVM 1.2，固定 SV 种子为 1。PATH 应能找到 xvlog、xelab、xsim，SPI 联合仿真还需要 xvhdl。所有待编译源码都在本地。复跑无需联网。

```powershell
python labs/uvm/audit.py
python labs/uvm/run.py alu
python labs/uvm/run.py bridge
python labs/uvm/run.py async
python labs/uvm/run.py spi
```

第一条命令只检查已保存的证据，不启动仿真。其余命令逐个在临时目录中编译 RTL、测试平台和独立的被动检查器，执行所有已列测试。复跑控制台全文在 labs/uvm/.build/项目名.log。页面读取 logs 中随课程保存的准入记录，包含文件 SHA-256、工具版本、命令、种子、事务和摘要。若编辑了源码，audit.py 会报告它与准入版本的不同。不要用空跑或旧日志替换准入记录。

## 实测记录

2026-12-29 本机共运行 11 个有功能激励的用例，其中 10 个为 UVM，1 个为纯 SV。另运行了 SPI 的 base_test 以确认组件可以搭建。该入口没有发送任何总线事务，不计入功能用例。所有正常测试均到达结束标记，UVM 报告的 warning、error、fatal 都为零。一次固定回归只证明表中覆盖的场景。

| 教学项目与固定版本 | 正常结果 | 复查重点 |
| --- | --- | --- |
| [ALU](https://github.com/yzecharia/alu-uvm-testbench/tree/b64fdf16bda2dfb3ab7eff975551c45f1d624c5c) | [2 例](logs/alu.log)，加法和随机各 10,000 笔 | 逐笔检查结果及 1 拍或 3 拍的采样延迟。覆盖组读数为 74.50% 与 94.17%，尚未覆盖全部交叉项。 |
| [AXI4-Lite 到 APB](https://github.com/Shreyas-Pattar/axi4-lite-to-apb3-uvm-verification/tree/7ce5eb190bba83329d91e0daaacbb96f9e9a0db6) | [1 例](logs/bridge.log)，14 写、20 读、2 个注入错误正确映射 | 额外检查等待阶段控制稳定、正常与错误响应、数据和队列清空。主端同时送出写地址和数据，仅全字写、单笔在途。 |
| [异步 FIFO](https://github.com/Mahendr99ar/async-fifo-uvm/tree/00e88d7953ab3ec5e8b3f91d53b68b8742597903) | [4 例](logs/async.log)，三组 UVM 比对 297、87、500 笔，自检顶层另核对 905 笔 | 检查尝试写与真正接收、读取和匹配数。功能仿真无法量化物理亚稳态风险。 |
| [SPI 与 GPIO](https://github.com/VladimirB5/uvm_vivado_test/tree/0a69f6e33df5a910764c06a2ea206d08a050562b) | [4 例](logs/spi.log)，7 + 14 + 200 + 200 共 421 帧 | 从引脚重建帧，核对寄存器读回、输入使能、输出、中断位图和读清后的 IRQ 电平。本设计的 SS 高有效。 |

## 用故障验证检查器

在上述任一仿真命令末尾追加 --fault，例如 `python labs/uvm/run.py bridge --fault`。程序只改动临时副本。只有检测到预设失败特征才会打印 DETECTED intentional fault。复跑记录单独保存为 .build/项目名.fault.log，故障测试不进入正常通过数。本机四项均实际执行并检测成功。

| 参数 | 人为改动 | 观察到的首个关键现象 |
| --- | --- | --- |
| alu | 加法改减法 | 第一笔 206 与 198 应得十六进制 0194，实得 0008 |
| bridge | 屏蔽读错误响应 | 第 12 笔访问被检查器定位为 response mapping 错误 |
| async | 读数据最低位取反 | 首个记分板差异为期望 1a，实得 1b |
| spi | GPIO 输出取反 | [首帧后输出针脚与 SPI 预测不符](logs/spi.fault.log) |

### 从引脚复算中断位图

在 [SPI 正常日志](logs/spi.log) 中搜索 `IRQ_BITMAP`。basic_test 第 6 帧写入中断使能后，输入从 A6 变为 5D。两次输入按位异或得到 FB，再与输入使能和中断使能两个 FF 掩码相与，预期仍为 FB。第 7 帧读地址 6 时实际收到 FB，片选开始时 IRQ 为 1，结束时已降为 0。这里读取的是清除前的状态，随后 RAL 镜像显示 00。

这一检查仅针对输入稳定、使能掩码不变且中间恰有一次 GPIO 输入变化的定向步骤。离线审查还会对照监视器日志核实变化次数。若有多次变化，应逐次按位或累积中断，不能只用首尾值异或。

另做了一次独立的[位图故障注入](logs/spi.bitmap.fault.log)。在临时副本的 `RTL/spi_gpio_top.vhdl` 中，仅将地址 6 读回分支的 `int_sts_s` 换为 `(int_sts_s xor x"01")`。基本测试读到非零的 FA，新检查器报告 `PROBE_FAIL IRQ bitmap expected=fb actual=fa`。这份记录与标准 `--fault` 的输出取反实验分开保存，均不计入正常通过数。

## 适配与边界

- 四份上游 RTL 和测试平台均以 MIT 许可保存。各子目录保留原 LICENSE 和完整提交号 commit。课程没有复制预编译 UVM 库。源码精读采用的 Accellera 版本与仿真库不同，不能直接套用行号。
- ALU 教学副本在 driver.svh、result_monitor.svh 两处为 $fatal 增加标准的首参数 1。SPI 教学副本修正 basic_test.sv 的输入日志标签，并在 spi_gpio_scoreboard.sv 为写事务保存快照、拒绝丢失入队、核实重复写。没有改动正常测试的 DUT。独立检查器集中在 checks 目录。
- SPI 教学副本还在 irq_scoreboard.sv 和 gpio2reg_predictor.sv 的 4 个 try_put 调用点检查返回值。观察到的 IRQ、预测的 IRQ、读清请求或 GPIO 变化若入队失败，都会报告 UVM_ERROR，阻止该次测试通过。
- 桥的原始 apb_seq_item.sv 中区间使用 :=，等待 0 拍、1 至 3 拍、4 至 8 拍的组权重实际为 50、105、75。源码注释的百分比不能作为已验证的目标。data_delay 虽被约束，但该驱动器只使用 addr_delay。
- XSim 预编译 UVM 库报告 XSIM 43-4468，大于 8 位的 randc 会按 rand 处理。课程未依赖此类变量的循环不重复性。XSim 还会报告 43-4127，忽略 FIFO 中 4 条 cover property。checks/async.sv 逐项记录进满、满写、再读空和空读事件。4 条 assert property 仍随 DUT 编译，覆盖组读数保留在日志。其他未评审警告会阻止本脚本判定通过。
- XSim 的内置 UVM 源路径有时含非 UTF-8 字节，日志以转义形式保存。加载独立检查器或更换仿真器可能改变随机序列，复查数字时以对应日志为准。独立运行参数按 [AMD UG900 的 UVM 说明](https://docs.amd.com/r/2023.2-English/ug900-vivado-logic-simulation/Universal-Verification-Methodology-Support) 配置。

## 筛选记录

[discovery.json](discovery.json) 保存三组 GitHub 仓库检索命中，去重后为 104 个。仅命中关键词不代表已完成源码评审。筛选时优先看许可证、可追溯的完整电路和测试平台、参考模型、失败信号、检查覆盖量，以及能否在当前工具上执行全部功能测试。以下为未进入课程的评审示例。

- [同步 RAM](https://github.com/tawfeek202/Memory-UVM-Verification-Environment/tree/5c424feb8e20813c27931cd1d0cad0895df1224a) 在本次 XSim 运行中完成了序列，UVM_ERROR 与 UVM_FATAL 都为零。记分板没有输出预期的 64 条读回比对，不能据此认定验证成功。
- [单比特加法器](https://github.com/RahulGowdaEL/simple_adder_verification/tree/38c9a9a857794f34d10908724fc28e8f7b7d7365) 在静态审查中发现顶层接口名称、测试注册名称互不一致，比较失败也只记录为普通信息。
- [AXI4 VIP](https://github.com/jsphtkn/uvm-amba-axi4-vip/tree/6c484cd54e25963453a9f8d99a525ff9b354df54) 的部分组件仍在开发，暂不将整套环境作为完成项目收录。
