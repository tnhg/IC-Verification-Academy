# 第 24 轮 UVM 字段迁移核验

核心问题是 `b.copy(a)` 后能否用 `a.compare(b)` 验收时间戳。测试覆盖一组 8 位字段和 SPI 工程的原始 `irq_item`，分开记录自动操作和手写容差。全部材料见 [跨版本对照实验](../../labs/flagbridge/README.md)。入口是岗位课 `job-field-migrate`。

## 对照怎么选

| 变动 | 查阅或运行的证据 | 结论限于本次固定版本 |
|---|---|---|
| 从 Vivado 2023.2 的预编译 UVM 1.2 迁到原 Accellera 2020.3.1 | [x12 第 81 行](../../labs/flagbridge/logs/x12.log) 与 [a31 第 4638 行](../../labs/flagbridge/logs/a31.log) | 同样只给字段写 UVM_NOCOMPARE，两边都跳过比较，前者复制和打包，后者都跳过。这里同时换了工具和库，单独这组不能排除工具因素。 |
| 固定 Verilator 5.052、原 Accellera 2020.3.1、UVM_NO_DPI 和同一测试台，只变一个编译定义 | [默认](../../labs/flagbridge/logs/a31.log)、[说明文件写法](../../labs/flagbridge/logs/a31-readme.log)、[源码写法](../../labs/flagbridge/logs/a31-legacy.log)，命令都在第 34 行 | [README 第 195 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/README.md#L195) 写 UVM_LEGACY_FIELD_SEMANTICS。实际需要 [第 829 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_object_defines.svh#L826-L831) 的 UVM_LEGACY_FIELD_MACRO_SEMANTICS。本次实测只有后者恢复字段复制。 |
| 将同一测试台交给 credit 使用的 [Verilator 适配库](https://github.com/verilator/uvm/tree/1eab10a7995c7846dcad7305b995ddb265880433) | [v32 第 4634–4649 行](../../labs/flagbridge/logs/v32.log) | 自报 2020.3.2，启用 DPI。这个有限集合上与默认 2020.3.1 的字段行为相同。没有据此断言两份库完全等价。 |
| 固定库，只给字段补 UVM_DEFAULT | [课堂变体第 18 行](../../labs/flagbridge/explicit_pkg.sv) 与 [原类第 12 行](../../labs/uvm/spi/TB/irq/irq_item.sv) | 改用 UVM_DEFAULT 与 UVM_NOCOMPARE 的按位或，两套 2020 默认模式都能精确复制时间。补开的还包括打印、打包等操作，工程采用前要复核这些额外行为。 |

## 怎样排除伪通过

- 标记源和目标分别预填 5A、CC，先比较、打包，再复制。零值标志与单独正向位也是独立对照。零值与省略参数有不同含义。两份默认 2020 库对标志 0 都没有单独产生 NO_FLAG，不能用警告数代替操作结果。
- [中断实测](../../labs/flagbridge/logs/a31.log) 第 4649 和 4652 行仅差 1 ps。复制前两边标志相同。比较后将目标 asserted 改成 0，再复制。目标 asserted 回到 1，时间仍为 1 ps。源为 2,000,001 ps 时比较通过，源为 2,000,002 ps 时比较失败。容差 2 μs 足以掩盖一次漏复制。[原计分板第 31–57 行](../../labs/uvm/spi/TB/irq_scoreboard.sv) 直接传送对象句柄，本实验未证实原项目在这段路径调用了复制。
- 两份 2020 库面对原 [fixture.sv](../../labs/fieldlab/src/fixture.sv) 时，静态检查都因第 103 行缺少成员 big_endian 失败。保留两个退出码 1 和完整诊断，不计仿真。跨版本台保留原来的五组输入、对象和故障，用同一份代码处理不同的打包布局。XSim 下所有原始 FLD_* 和 RESULT 逐行复现。
- 首次尝试为原 2020.3.1 编译整套 DPI 时，`uvm_hdl.c:43` 报 `hdl vendor backend is missing` 并退出 2。这次没有运行测试。根据原版 [uvm_dpi.svh 第 43–50 行](../../content/uvm/core/src/dpi/uvm_dpi.svh) 将三个 2020.3.1 构建都切换为 UVM_NO_DPI。所有源文件保持字节不变。报告保留 NO_DPI_USED、NO_VISIT_CHECK，不把这次结果扩大为支持 HDL 后门和全部组件名检查。
- 独立审计同一份例程的 15 个基线、15 个受控注错。原 V22 三个注错的首错依次为第 3、3、2 次。每次运行分别重复 6 个标记条件和 4 个 IRQ 条件。`test_evidence.py` 绕开日志文件哈希，在日志副本上验证 148 个语义篡改全部被识别。

## 可复核的源码边界

[Accellera 参考实现](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544) 与 [适配库](https://github.com/verilator/uvm/blob/1eab10a7995c7846dcad7305b995ddb265880433/src/macros/uvm_object_defines.svh#L797-L875) 的 `src/macros/uvm_object_defines.svh` 第 797–875 行逐字节一致。保留原换行提取该片段的 SHA-256 为 `8b47b16f882069932502d757d04026628b1479895d4491dc744392945f6fbb2a`。两份库的许可文本一致，均为 Apache-2.0。VladimirB5 的原件使用 [MIT](../../labs/flagbridge/SPI-LICENSE.txt)。XSim 随附宏在本机 `data/system_verilog/uvm_1.2/uvm_macros.svh` 第 619–647 行，文件 SHA-256 为 `89066e823eaab35a45d70fdcf02d0372cd131cf36580dc567c1d781244ad7d0a`。此处仅给定位和结果，未打包工具实现。

## 重复运行与参数省略

在独立工作目录重新执行 `python -B labs/flagbridge/run.py all`。五次构建和两次原件静态检查均按预期完成。[复跑摘要](rerun.log) 同时包含新旧两批的审计结果。随后用 [compare_rerun.py](compare_rerun.py) 逐行比对源码身份、编译命令、模拟输入输出、UVM 警告和错误等 [1,522 行固定记录](repeated.log)。这些行完全一致，未把时间戳、性能数据或运行环境路径纳入比对。复跑不再增加新用例数。

另做 [省略参数的静态检查](omit/README.md)。显式写 UVM_DEFAULT 在两个环境均通过编译或静态检查，省略该参数在 XSim 1.2 报参数数量错误，在 Verilator 搭配原版 2020.3.1 时展开为 UVM_DEFAULT。此处没有仿真。
