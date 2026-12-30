# 字段迁移对照实验

在站内打开 `#/lesson/job-field-migrate`。先看两个预填不同值的 8 位对象，再看原 SPI 中断对象，最后重放 [fieldlab](../fieldlab/README.md) 的三组检查。这里核对的是 UVM 字段行为。没有把课堂改写计为一个开源项目，也没有用它代替 SPI 的硬件回归。

## 三分钟看懂一份记录

1. [XSim 记录](logs/x12.log) 第 81 行和 [Accellera 默认记录](logs/a31.log) 第 4638 行都写着 `equal=1`。`a.stamp=5a`、`b.stamp=cc`，比较在复制之前执行。`UVM_NOCOMPARE` 让两个初值不同的对象比较相同。
2. 再读 `copied`。XSim 的 UVM 1.2 复制得到 `5a`，默认 2020.3.1 保留旧值 `cc`。下一行的教学对照把字段改为 `UVM_DEFAULT | UVM_NOCOMPARE`，两边均得到 `5a`。先声明要开启的操作，再明确排除其中的比较。
3. [原 irq_item](../uvm/spi/TB/irq/irq_item.sv) 第 12 行对 `time_val` 使用了同一写法。手写 `do_compare` 仍会在第 39–45 行检查时间差。默认 2020.3.1 第 4649 行中目标时间仍为 1，源时间为 2,000,001，差值恰好在 2,000,000 ps 容差内。第 4652 行只把源时间再加 1 ps，比较就失败。两行的 `asserted=1` 证明普通状态位已经从 0 被改回 1。检查快照完整性还要单独读时间值。
4. 对照 [显式副本](explicit_pkg.sv) 第 18 行。课堂将类型重命名、保留包内 1 ps 时间单位和手写比较，唯一的字段策略变化是显式加入 `UVM_DEFAULT`。第 4653、4655 行中目标准确保存了时间。[原计分板](../uvm/spi/TB/irq_scoreboard.sv) 第 31–57 行直接入队并比较，不要求在这条路径调用 `copy()`。此处定位的是增加快照或迁移时可能出现的风险。

## 五次构建用同一份课堂代码

各条轨迹均使用 [bridge.sv](bridge.sv)、[flags.svh](flags.svh)、同一份未改动的原 IRQ 包和三个未改动的注错文件。下表展示只写 `UVM_NOCOMPARE` 的标记。字段位数按打包返回值减去同库空对象返回值计算。

| 命令参数 | 实际编译环境 | 复制结果 | pack 返回 / 数组长度 / 字段位数 | 日志 |
|---|---|---|---|---|
| x12 | XSim 2023.2 预编译 UVM 1.2 | 5A | 8 / 8 / 8 | [第 81 行](logs/x12.log) |
| a31 | 原 Accellera 2020.3.1，UVM_NO_DPI | CC | 4 / 68 / 0 | [第 4638 行](logs/a31.log) |
| a31-readme | 同上，加 UVM_LEGACY_FIELD_SEMANTICS | CC | 4 / 68 / 0 | [第 4638 行](logs/a31-readme.log) |
| a31-legacy | 同上游版本，加 UVM_LEGACY_FIELD_MACRO_SEMANTICS 与 UVM_NO_DPI | 5A | 12 / 76 / 8 | [第 3846 行](logs/a31-legacy.log) |
| v32 | credit 的 Verilator 适配版，自报 2020.3.2，启用 DPI | CC | 4 / 68 / 0 | [第 4635 行](logs/v32.log) |

后三种 2020.3.1 配置中的每一种均使用 Verilator 5.052，仅在编译定义上有差异。[README 第 195 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/README.md#L189-L206) 的写法比 [实现第 829 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_object_defines.svh#L797-L875) 少了 `MACRO`。重编验证了该固定提交的实际行为。兼容开关恢复了本实验中的字段操作，但保留了新版打包布局。`0` 表示显式传入数值零，和省略宏参数是两个问题。本实验只测显式参数。

[uvm_packer.svh 第 415–444 行](../../content/uvm/core/src/base/uvm_packer.svh) 以两个迭代器之差报告位数，数组前 64 位保存迭代器。第 517–538 行打包非空对象时先加入 4 位标记。第 603–620 行按字段内低位在前写入。空对象基线的 `bits=4 size=68` 可以直接查 `FB_BASE`。仅凭 `pack()` 返回正数无法判断标记是否参与打包。

## 保留原版的编译阻断

未改动的 [fixture.sv](../fieldlab/src/fixture.sv) 第 103 行调用 `packer.big_endian`。Verilator 在两份 UVM 2020 源码下均报告该成员不存在。见 [a31-lint](logs/a31-lint.log) 与 [v32-lint](logs/v32-lint.log) 第 2958 行。这是两次预期静态检查失败，均未仿真。

[inputs.py](inputs.py) 固定原件指纹，逐处匹配后生成跨版本测试台。加入 IRQ 包和探针，保留 `legacy_stamp` 类与原先记录，替换写死的 UVM 1.2 宽度和行为断言，去掉专用的位序旋钮。数组长度与本库基线数组比较。每个实测位串都由离线模型独立复算，包括 2020 的前 64 位与对象标记。XSim 下所有原始 `FLD_*` 和 `RESULT` 记录均对照 fieldlab 归档逐行复核。

一次构建执行三组正常和注错。每组只在第 3 次漏比地址、第 3 次漏打印地址或第 2 次误打包标记中出现对应一项。三种负例都要求仿真退出码为 0，且指定的 `UVM_ERROR [FLD_CHECK]` 恰好一次。基线要求 UVM 错误与致命错误均为 0。五次构建共 30 份记录，包含 150 次字段用例输入。探针在每次仿真重复 6 个标记与 4 个中断条件，分别有 180 和 120 条观测，不等同于独立输入的数量。

## 警告和边界

- XSim 保留预编译库 RANDC 宽度警告。教学输入均为直接赋值，未依赖该随机变量。每次 UVM 报告中 warning 数为 0。
- 原版 2020.3.1 的 [DPI 后端选择](../../content/uvm/core/src/dpi/uvm_hdl.c) 不含 Verilator，采用该库 [UVM_NO_DPI 入口](../../content/uvm/core/src/dpi/uvm_dpi.svh)。三种配置每次都保留 `NO_DPI_USED`、`NO_VISIT_CHECK` 各一次。本实验不覆盖 HDL 后门或组件名检查。v32 使用其自带 DPI 后端。
- 每次 2020 运行均有两条 `UVM/FIELDS/NO_FLAG`，分别指向 `bridge.sv(40)` 和 `irq_item.sv(12)`。查 `uvm_object_defines.svh` 第 800 行，显式传入零不满足其附加判断，所以没有第三条同类警告。兼容组两条警告的正文也会变化。警告数相同不能推断字段行为相同。
- Verilator 使用 `-Wno-fatal` 让宽度和时间单位等编译警告保留在完整日志中。审计另外校验测试身份、版本、各命令退出状态、报告计数、每行输入、比较、打印、打包、边界结果与模拟结束位置。日志标准化了本地绝对路径和行尾，未移除编译或运行诊断。

## 复跑与离线核对

在平台根目录执行。离线审计无需模拟器或网络，测试会用日志副本逐项验证篡改拒绝逻辑。

```text
python -B labs/flagbridge/audit.py
python -B labs/flagbridge/test_evidence.py
```

实测环境为 Windows PowerShell、Vivado 2023.2 和 WSL Ubuntu-20.04。Verilator 复用 [credit 的私有工具缓存](../credit/README.md)，首次准备见其“环境和命令”。脚本只读该缓存。Windows 请将 Vivado bin 加入 PATH。指定一个参数只重跑一组构建。

```text
python -B labs/flagbridge/run.py x12
python -B labs/flagbridge/run.py a31
python -B labs/flagbridge/run.py a31-readme
python -B labs/flagbridge/run.py a31-legacy
python -B labs/flagbridge/run.py v32
python -B labs/flagbridge/audit.py --fresh
```

也可以用 `python -B labs/flagbridge/run.py all` 顺序执行所有组。每次在独立临时目录构建，记录只写入 `.runs`，不会自动更新前端归档或指纹。单组命令核查该组的六次运行。`--fresh` 检查全部五组最近的文件，不据此认定文件在同一轮产生。

## 来源与许可

- [VladimirB5/uvm_vivado_test](https://github.com/VladimirB5/uvm_vivado_test/tree/0a69f6e33df5a910764c06a2ea206d08a050562b) 的 IRQ 类使用 [MIT](SPI-LICENSE.txt)。原件位于 [平台 SPI 目录](../uvm/spi/TB/irq)，课堂变体保留对应许可证。
- [Accellera UVM 2020.3.1](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544) 使用 [Apache-2.0](../../content/uvm/core/LICENSE.txt)，保留 [NOTICE](../../content/uvm/core/NOTICE.txt)。按本地 192 项 [manifest](../../content/uvm/manifest.json) 核对 Git blob 后原样编译。
- [Verilator UVM 适配库](https://github.com/verilator/uvm/tree/1eab10a7995c7846dcad7305b995ddb265880433) 使用 [Apache-2.0](https://github.com/verilator/uvm/blob/1eab10a7995c7846dcad7305b995ddb265880433/LICENSE.txt)。自报 2020.3.2，不将该适配库视为未经适配的 Accellera 原版。`uvm_object_defines.svh` 第 797–875 行与精读版相同，两份库的其他内容有差异。
- XSim 使用本机 `-L uvm`，不随实验重新分发工具或预编译库。本机 2023.2 的 `data/system_verilog/uvm_1.2/uvm_macros.svh` 第 619–647 行分别检查 NOCOPY、NOCOMPARE 与 NOPACK。
