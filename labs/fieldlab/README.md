# 给 UVM 事务做一次字段评审

从 SPI 的方向、地址、数据出发，给课堂对象额外加一个 8 位本地采样标记 stamp。两条记录表示相同命令，当且仅当 write、address、value 全都相同。stamp 只作调试用途。本课拿这条规则分别检验 UVM 自动比较、格式化文本判等与打包位串判等。后两项用于展示误用风险。

这是平台自编的 UVM 微实验。没有运行 SPI 总线、DUT 或外部项目，也没有修改原项目。每次都在同一类的两个独立对象之间操作。切换实验时只改一项字段策略。

## 运行

使用 Vivado Simulator 2023.2 的预编译 UVM 1.2。将 xvlog、xelab、xsim 加入 PATH 后，在仓库根目录运行以下命令。

```text
python labs/fieldlab/run.py fld-compare
python labs/fieldlab/run.py fld-print
python labs/fieldlab/run.py fld-pack
python labs/fieldlab/run.py all
python labs/fieldlab/run.py all --audit
python labs/fieldlab/test_evidence.py
```

单题编译一次，跑正常和故障两条轨迹。all 一次编译跑六条。只有两条证据都与独立模型一致、故障确实被拦截，才打印 PASS 和 negative_control=detected。默认输出留在本地 .build，归档不变。维护时才用 all --record 更新整套 logs 和 evidence.json。末两条命令可在没有仿真器时复核归档及损坏拒绝。六份日志统一为 LF，去除行尾空格、制表符和本机目录前缀，保留编译和仿真的输出、退出状态及命令。XSim 在 UVM 内部报一条 XSIM 43-4468 的 RANDC 警告，本例不调用随机化。额外的警告、错误和缺行都会使校验失败。

## 按记录还原实验

1. 打开 src/fixture.sv 第 7–29 行。基准命令 write=1、address=2、value=十六进制 A5、stamp=十六进制 11。正常组仅排除 stamp 的自动比较、打印与打包。查看 src/fld-*.sv 第 7 或 9 行，确认各自只改了哪条规则。
2. 在 FLD_LEGACY 查一个独立的小对象。只给 stamp 传 UVM_NOCOMPARE。先比 5A 和 CC，再打包 5A，最后复制。实测 equal=1、bits=8、copied=5a。这个独立探针没有影响命令的字段设置。
3. 从 FLD_BASE 与第 0 行 FLD_PRINT 开始，按 FLD_INPUT 的 n=1 至 5 逐行看。每次先恢复基准值，再依次执行原样、仅改标记、仅改地址、仅改数据、仅改方向。每隔 1 ns 采一组，这是测试台人为分隔，和 SPI 时钟无关。
4. FLD_VIEW 的 equal、text_equal 和 packed_equal 都是相对本轨迹的基准对象。FLD_CHECK 的 want 是三字段的独立相等关系，got 是题目指定的那一种判等结果，bad 表示是否违反了规则。RESULT 里的三个相等计数只统计相等次数。first 记录首次判等错误，0 表示没有。这与可见位宽变化的时点有区别。
5. 对照汇总，正常应为 2、2、2，宽 12。误把地址排除比较时为 3、2、2，第 3 组漏报。对地址关闭自动打印时为 2、3、2，第 3 组字符串漏报。允许标记进入位串时为 2、2、1，宽 20，第 2 组误报。每条故障只在 5 ns 的 check_phase 汇总一次 FLD_CHECK 错误。
6. 打印器固定名称并关闭引用号、类型名和位宽信息，比较器将差异说明的冗长度调到 UVM_HIGH。没有逐条差异消息时，仍需读 compare 的返回值和 FLD_CHECK。Python 核验从五组常量独立推导字段、文本、位串、比较、时刻与计数，逐条匹配仿真，另核对构建、版本、退出、报告和源文件摘要。

## 版本与项目边界

[Accellera 2020.3.1 字段宏](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_object_defines.svh#L797-L875) 是精读来源。第 829 行未打开 UVM_LEGACY_FIELD_MACRO_SEMANTICS 时要求正向标志。课堂主对象显式使用 UVM_DEFAULT 加排除项。单独的 UVM_NOCOMPARE 探针只报告 XSim 1.2 的实测，不能移植为默认 2020.3.1 预期。新版打包器还保留游标、写入对象标记，慎用本课的位数推论。没有在 XSim 中冒充运行 2020.3.1。

真实工程可读 labs/uvm/spi/TB/spi/spi_sequence_item.sv 第 5–13 行和 spi_driver.sv 第 30–47 行。驱动器在 MOSI 上对 write 取反。此处 pack 只按内部字段拼接，未作取反。另看 labs/uvm/spi/TB/irq/irq_item.sv 第 7–12、27–47 行。工程中的 time_val 是 time 类型，排除了逐位自动比较，还由手写代码核对默认 2 μs 的容差。课堂 stamp 是缩小的本地标记，没有容差规则。
