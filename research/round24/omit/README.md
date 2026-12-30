# 省略参数、显式传零、使用默认常量

[同一个短例](field.sv) 不定义 OMIT 时在第 11 行显式传 `UVM_DEFAULT`。定义 OMIT 后，第 9 行省略这个实参。以下是两种工具的静态检查，均未运行仿真。

| 环境 | 显式 UVM_DEFAULT | 省略实参 |
|---|---|---|
| [XSim 2023.2 预编译 UVM 1.2](logs/x12.log) | xvlog 退出 0 | 退出 1。日志第 9 行 VRFC 10-8522 指出宏需要两个参数，只收到了一个。后续几行是展开后的连带报错。 |
| [Verilator 5.052 与 Accellera 2020.3.1](logs/a31.log) | lint 退出 0 | lint 退出 0。日志第 188 行的宽度警告展开给出了 UVM_DEFAULT 与 UVM_COPY 的按位与。 |

核对 [2020.3.1 宏定义第 852 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_object_defines.svh#L852)。这个实现把省略的第二参数补成 UVM_DEFAULT。XSim 1.2 的本地 `uvm_macros.svh` 第 619 行要求两个参数。要在这两套环境使用默认策略，显式传 `UVM_DEFAULT` 更稳妥。显式传数值 0 又是另一种写法。可在 [五组运行](../../../labs/flagbridge/README.md) 查 `zero_stamp` 的打包和复制结果。

在平台根目录运行。首条只查归档。第二条使用与 flagbridge 相同的 XSim、WSL Ubuntu-20.04 和 credit 工具缓存。第三条核对本次生成的文件。

```text
python -B research/round24/omit/audit.py
python -B research/round24/omit/check.py
python -B research/round24/omit/audit.py --fresh
```
