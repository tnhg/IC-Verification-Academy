# 随机化失败后，驱动器拿到了什么

三个课堂微实验共用一份自检测试台。计划中的字节必须经过生成、发送和采样，核查点分别保留原始记录。每题的正常与故障组都在同一个编译快照上运行，第二组只增加 `+FAULT`。这是平台编写的教学实验，不计入外部开源项目。

## 复跑与离线核验

命令从仓库根目录执行。Python 3.10 以上，真实复跑需要把 Vivado 2023.2 的 bin 目录放入 PATH。该版本 XSim 自带 UVM 1.2。

```text
python labs/randomlab/run.py rnd-guard
python labs/randomlab/run.py rnd-macro
python labs/randomlab/run.py rnd-hook
python labs/randomlab/run.py all
python labs/randomlab/audit.py
python labs/randomlab/test_evidence.py
```

单题也会重新构建。`all` 共用一次 xvlog、xelab 构建，再运行六次 xsim，种子固定为 1。脚本在本目录 `.build` 下隔离编译，保留最近一次运行的日志，不覆盖课堂归档。`run.py all --audit` 等价于离线逐题验证。维护者可以在人工核对结果后用 `run.py all --record` 整组重建归档与散列。若故障现场的字节变化，脚本会阻止直接替换课堂结果，需要同时复核题目、课程及现有材料。

只有两组都达到预定结果才打印 `PASS <id>`。正常组无 UVM 错误。故障组必须恰好有一个 `RND_CHECK` 错误，且原因、动作次序、字段、时间、引脚记录、无意外报告和结束记录均核对成功。`rnd-macro` 故障组还需恰好一次 `RNDFLD`。不要只看 xsim 的退出码。

## 从回放还原一次实验

教学接口只有时钟、valid、data，没有背压、响应或待测芯片。时钟周期 10 ns，上升沿为 5、15、25 ns。课题限定为一次单字节有效发送。在上升沿 valid 为 1 时，监视器才登记一次接收。驱动器在下降沿撤销 valid 并调用 item_done。序列结束后再留一个采样沿，以便检查有没有多出有效传输。

| 日志 | 哪段代码产生 | 能说明什么 |
| --- | --- | --- |
| RND_BEGIN / RND_TRY | 测试类、题目序列 | 计划目标与本次内联约束，二者可能不同 |
| RND_PRE / RND_POST | fixture.sv 26–34 | SV 在这次求解前后调用的方法。ready 由实验自行维护 |
| RND_RETURN | 手写序列 | 本次 randomize 的返回值，宏内部没有这条打印 |
| RND_BLOCK | rnd-guard.sv 18–20 | 在申请第二次授权前退出 |
| RND_GRANT / RND_MID / RND_DONE | fixture.sv 44–56，rnd-hook.sv 3–10 | 序列 pre_do、mid_do、post_do 中的观测 |
| RND_DRIVE | fixture.sv 69–79 | 驱动取件，随即赋值给接口 |
| RND_PIN | fixture.sv 92–99 | 监视器采样，只使用接口信号 |
| RESULT / RND_CHECK | fixture.sv 141–148 | 取件数、缺少成功标记的取件数、引脚次数及末值与计划的对照 |

`invalid` 统计的是驱动拿到 ready 为 0 的对象次数。它不会把已成功求解、后来被改写的数据计入其中。求解前的 ready 清零和成功后的置一都是教学观察手段，不属于 UVM 内置字段，也不是接口信号。

| 用例 | 正常 | 受控故障 |
| --- | --- | --- |
| rnd-guard | 先发送 34，再尝试无解的 F2，在申请授权前拦截 | 忽略失败，15 ns 多采到 DC |
| rnd-macro | 约束为 3C，5 ns 正确采到 | 把约束写成 F2，出现 RNDFLD，仍在 5 ns 采到 2A |
| rnd-hook | 求解和采样均为 52 | 求解成功，mid_do 把 52 改为 53，5 ns 采到 53 |

上表字节均为十六进制。类硬约束只允许 20 到 7E，内联 F2 与它冲突。DC 与 2A 是这个版本、这个测试台、这些归档日志里的观察值，不能要求换仿真器后仍得到同样的失败现场。特别是 guard 第二次进入 pre_randomize 时字段为 34，失败后为 DC。不要从本例归纳语言对失败值的普遍保证。工程代码应检查返回值，禁止把失败产物当作有效激励。

## 为什么保留警告

1. 编译阶段的 `XSIM 43-4468` 来自随工具提供的 UVM 包对大于 8 位的 randc 变量的处理。实验使用普通 8 位 rand，所有成功目标由等式唯一确定，不依赖 randc 的不重复行为。
2. rnd-guard 两组和 rnd-macro 故障组都有一次预设冲突，必须保留 XSim 的 `randomize failed to meet constraint`。正常组的 guard 正是在验证这个失败被挡住。
3. rnd-macro 故障组还有 UVM 的 `RNDFLD`。这与前一条诊断来自同一次随机化。默认报告动作下宏继续调用 finish_item。

日志记录全部输入文件的 SHA-256、命令、输出和退出码，换行统一使用 LF，去掉本机工作路径和厂商安装前缀。`evidence.json` 记录归档散列。`audit.py` 独立按约束交集、动作顺序、采样时钟和预期报告检查。复跑时失败后首次观测到的字节只用作追踪起点，后续必须沿驱动、采样和小结一致传递。离线归档再额外核对整份散列和题目的固定结果。`test_evidence.py` 在内存改坏时间、载荷、回调、警告、报告与日志配对，确认不会误报通过。

## 源码版本

- [Accellera UVM 2020.3.1 的序列宏](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_sequence_defines.svh#L155-L177) 中，第 160–162 行在求解失败时报告警告，第 163 行仍调用 finish_item。精读版将 uvm_do 的创建和随机发送拆成两个动作。
- [默认序列启动](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequencer_base.svh#L1460-L1489) 有明确的失败返回分支。它用于比较库中不同的处理策略。三个实验都用测试类显式启动序列。
- [发送前后的 UVM 回调](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequence_base.svh#L1106-L1116) 展示 mid_do 先于 send_request，post_do 晚于完成通知。
- 实际编译使用随 XSim 分发的 UVM 1.2。此安装中的 `data/system_verilog/uvm_1.2/uvm_macros.svh` 第 3971–3972、4006–4015 行可查到 uvm_do_with 的展开。宏名、参数位置和警告文字与精读版不同。实验仅使用现有安装，未打包厂商库。
