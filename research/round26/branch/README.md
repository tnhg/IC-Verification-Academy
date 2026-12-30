# 两个都对的分母

打开[覆盖率评审](http://127.0.0.1:38180/#/lesson/job-apbi2s-coverage)，先按源码合并，再保留实例。两个结果均来自 [APB I²S 固定版本](https://github.com/Arvern-Silicon/arvern-ips/tree/6ec96869c094f97edbe229ecf536540741a1a7c3/apb_i2s) 的一次完整 `./run_all -cov`。本页只追一行 RTL。全设计结果和 26 条豁免的核验见[项目说明](../../../labs/apbi2s/README.md)。

## 如何复核

在根目录运行 `python -B research/round26/branch/audit.py`。只读[原始数据库与报告](full-cov.tar.gz)，不要求安装仿真器。先校验文件摘要，再按顺序读取 325 份 dat、结果清单和报告。逐条解析分支类型、文件名、列号、层级与 page，逐项比较报告中的最大值、有非零计数的文件数及是否豁免，最后检查[网页使用的数据](branch.json)。增加 `--record` 会用归档重新生成此 JSON。网页还会核对 JSON、两段 RTL、Icarus 扫描记录和 Verilator 覆盖报告各自的摘要。原始压缩包只用于离线复核，浏览器不必下载它。

- `rows` 的前四列依次为配置、测试名、结果和分支 page 的模块部分。之后是选内部、选外部的两个计数以及对应的两条 dat 行号，从 1 开始。
- `missing` 是同样的前三列。两种仅发送构建共 50 份文件没有这对分支记录，不能擅自补两个零。
- `inst` 保存四种 page 下每个方向的最大计数、非零文件数。`acc` 在四种实现之间合并同源码位置。本例的层级、列号等其余字段相同，其他模块不一定如此。若要复核另一个位置，需要重新选择标识字段。
- 页面参数行来自同名配置的 Icarus 扫描，计数则全部来自 Verilator。两次仿真分别有自己的证据。

## 先查缺口，再提处理意见

[接收选择](../../../labs/apbi2s/vendor/apbi2s/apb_i2s/rtl/verilog/apb_i2s_core.v#L314)按 `loopback_i` 选择发送值或外部输入。保留这对检查点的 275 份记录中，有 10 份虽然跳过测试，初始化阶段已经产生外部输入方向的计数。另有 14 份跳过且无该点。实际测试结果为 301 通过，24 不适用。

| page 中的模块 | 配置范围 | 已命中方向 |
| --- | --- | --- |
| apb_i2s_core | 默认等七组 | 两个 |
| apb_i2s_core__A0 | mixed、sync_rst | 两个 |
| apb_i2s_core__Tz3 | rx_only_open | 外部输入 |
| apb_i2s_core__Tz4 | rx_only | 外部输入 |

`rx_only` 和 `rx_only_open` 均设置 `TX_EN=0`。[顶层第 111 至 112 行](../../../labs/apbi2s/vendor/apbi2s/apb_i2s/rtl/verilog/apb_i2s.v#L111)将参数转换为 `TX_USE` 和 `RX_USE`。第 343 行要求两者都启用才允许写入环回，第 398 行把控制值送入内核。仅接收配置里，继续改种子无法选到内部发送。

合并视图是 2/2，实例视图是 6/8。本行未豁免。保留原分母，提议由评审人核对配置限制。若参数、连接、控制寄存器写入逻辑或编译器插桩改变，重新检查。全设计逐实例分支仍是 794/800，本例只解释其中两项。
