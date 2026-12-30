# APB3 忙时写入与 UVM 显式预测

一份真实外设，十次相同的 APB 访问，五种验证环境配置。要回答的问题是，硬件明明正确忽略了一次写操作，为什么 UVM 还能报错，又为什么关闭一次检查就看似正常了？

## 复跑与离线核验

从平台仓库根目录运行。前两条只需 Python 3，后两条需将 Windows Vivado 2023.2 的 bin 加入 PATH。

```text
python labs/predlab/audit.py
python labs/predlab/test_evidence.py
python labs/predlab/run.py all
python labs/predlab/run.py busy
```

单独运行可选 normal、busy、quiet、alias、reset。`all` 只编译一次，分五次启动仿真。原始证据在 `logs/`，复跑写入 `.runs/`。每项 PASS 表示真实事件与该教学配置的预期一致。预期需要错误的组若悄悄通过，也会被校验脚本拒绝。

| 配置 | 与正常组相比 | 预测发布 | 读前不一致 | UVM_ERROR | 错配位置 |
| --- | --- | ---: | ---: | ---: | --- |
| [normal](logs/normal.log) | 地址规范化、忙时保持、读时检查、复位同步均启用 | 7 | 0 | 0 | 无 |
| [busy](logs/busy.log) | 漏掉忙时保持 | 7 | 1 | 1 | 第 6 笔，145 ns |
| [quiet](logs/quiet.log) | 漏掉忙时保持，并关闭读时比较 | 7 | 1 | 0 | 第 6 笔，145 ns |
| [alias](logs/alias.log) | 未将非规范地址换成映射地址 | 6 | 1 | 1 | 第 2 笔，65 ns |
| [reset](logs/reset.log) | 第二次硬复位未同步模型 | 7 | 1 | 1 | 第 9 笔，225 ns |

各组都只统计 WDATA 的预测。第 3、4、8 笔 CTRL 会被总线监视器和适配器看到，课堂寄存器模型只登记 WDATA，因此这三次没有寄存器发布。五次仿真退出码均为 0，最后一次读出的值和最终镜像也全为 0。

## 逐行对照第 5 和第 6 笔

第 4 笔在 105 ns 启动 SRAM 操作，时钟周期 10 ns，135 ns 完成。第 5 笔在 125 ns 写 WDATA，处于忙窗口，设备接受 APB 传输并忽略这次寄存器更新。第 6 笔在 145 ns 读取 WDATA。下表的行号取自对应归档，数值是十六进制。

| 行及事件 | normal | busy | quiet |
| --- | --- | --- | --- |
| 92 引脚完成写 | FEEDFACE | FEEDFACE | FEEDFACE |
| 93 适配后写数据 | FEEDFACE | FEEDFACE | FEEDFACE |
| 94 钩子准备预测 | keep=1，11223344 | keep=0，FEEDFACE | keep=0，FEEDFACE |
| 95 发布、96 写后镜像 | 11223344 | FEEDFACE | FEEDFACE |
| 97 读前镜像 | 11223344 | FEEDFACE | FEEDFACE |
| 97 引脚实际读回 | 11223344 | 11223344 | 11223344 |
| 97 独立比较 stale | 0 | 1 | 1 |
| 98 适配后的读值 | 11223344 | 11223344 | 11223344 |
| 读时比较 | 无错 | 99 寄存器错误，100 字段详情 | 未启用 |
| 钩子、发布、读后镜像 | 99–101，11223344 | 101–103，11223344 | 99–101，11223344 |

[fixture.sv](fixture.sv) 第 63–73 行完成适配，第 76–91 行保留受阻写之前的镜像，第 94–99 行记录 reg_ap 发布的条目。第 102–151 行的监视器从引脚请求、旧 EN 和已知的三拍操作延迟独立推算忙态。PRED_PIN 中 busy 是这个推算值，before 是模型读前快照，stale 是课堂监视器自己比较的结果。第 145 ns 的 busy 组，PRED_MAP 后先出现 RegModel 错误和字段详情，再进入读操作的 pre_predict。这两条报告的严重级别分别是 ERROR 和 INFO，因此该 ID 的计数为 2，错误数为 1。

本例故意保留两种观察点。PRED_PIN 展示总线实际数据，PRED_PUB 展示寄存器条目经过策略调整后传给订阅者的值。忙时保持旧镜像依赖旧镜像本身正确，不能替代独立的硬件读回。此处只有单拍、单映射、无重入的同步 write 调用，在一次调用期间传递忙状态。多拍、并发或运行中可变延迟需按自身协议重新设计。

## 另外两个控制条件

- alias 第 76–81 行。这个上游模块用 PADDR[7:2] 译码，地址 0F 和 0C 都指向 WDATA。第 1 笔用 0F 访问。若直接拿 0F 查只登记了 0C 的映射，会漏掉一次预测。第 2 笔用 0C 读回才发现镜像仍为零。别名行为只针对这份 RTL 和它的规格。
- reset 第 110–117 行。第 8 笔发起写操作后，188 ns 异步复位使硬件 WDATA 清零。此组只漏掉第二次模型复位，旧镜像仍为 55667788。第 9 笔先比较后更新，因而第 10 笔没有第二次报错。总线监视器收到的 APB 交易不会自动表示硬复位。

## 证据与版本

* [原始 APB3 RTL](https://github.com/avanikumar/apb-uvm-verification/blob/912776f10e228f856ac2572d1f51f7df73307798/rtl/apb_regs.sv#L34-L73) 使用 [平台已收录的 MIT 项目](../apbsram/README.md) 固定清单中的 apb_regs.sv、apb_top.sv 和 sram_ctrl.sv，均未修改。UVM 测试台是平台新增的课堂材料。
* 实跑是 Windows XSim 2023.2，固定种子 1，分辨率 1 ps。使用预编译 UVM 1.2 的 xlnx_uvm_package.sv，第 27544–27563 行体现先做读时比较、再执行钩子、预测和发布，第 30835、30846 行分别打印寄存器和字段信息。日志移除本机绝对路径、统一 LF，保留库内 43-4468 RANDC 提示及 DPI 命名检查提示。该用例不依赖随机化和命名检查。
* 精读对照 [Accellera 2020.3.1 预测器](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/uvm_reg_predictor.svh#L219-L254) 和 [do_check 与错误服务](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/reg/uvm_reg.svh#L2776-L2837)。精读版通过访问方法读取寄存器条目，do_check 采用有效位掩码并调用错误服务。实跑版本直接访问条目属性，报告文本不带该有效位掩码。本例使用单一 32 位 RW 字段、无总线错误，只验证这些观察点的语义，没有在精读版上另跑仿真。
* [独立模型](model.py) 从十条固定刺激推演寄存器、复位、读前镜像和分支。核验器逐行匹配事件、报错位置、汇总与工具退出，并对照五次运行的引脚相同性。[证据测试](test_evidence.py) 绕开归档摘要，检查 631 份错误输入，包括把报错行挪到钩子之后的情况。
