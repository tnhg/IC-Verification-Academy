# 工厂替换，沿一条创建记录追到一次运算

课堂要求三路都用基类句柄 `and_tester`，却按计划执行不同操作。用固定输入 6 和 3，按位与、加法、乘法、异或分别得到 2、9、18、5，结果可以区分四种实现。先读题目的 SV 片段，标出规则登记点和三次创建，写下你预期的类型，再打开逐步回放确认。

本模块为平台编写的 UVM 课堂实验，没有实例化硬件 DUT，也不计入外部开源项目。所有计算只发生在测试台的虚方法中。真实 ALU 项目有单独的命令接口与结果检查。

## 三组对照

| 练习 | 唯一改变 | 正常组 ctrl / left / right | 故障组 ctrl / left / right |
| --- | --- | --- | --- |
| fac-type | 登记类型替换之后，左路直接 new | 2 / 9 / 9 | 2 / 2 / 9 |
| fac-path | 相对路径从 env_h.left 改成 env.left | 9 / 18 / 9 | 9 / 9 / 9 |
| fac-order | 交换精确实例规则和通配实例规则的登记次序 | 9 / 18 / 5 | 9 / 5 / 5 |

前面三次创建在同一个 build_phase 函数里按顺序执行，时间全是 0 ns。第一题的 ctrl 在登记类型规则前创建，其余两题在登记后创建。第一题还要区分工厂选择后的内部构造，和用户在创建点直接写 new。这两种情况都会调用构造函数。

第二、三题的 by_path 把测试组件 this 传作父对象。相对路径要接在 uvm_test_top 后。控件里的规则只显示相对部分。实例路径使用实际创建时传入的名字，ctrl 是测试的直接子组件，左右两路的父实例是 env_h。第三题 `env_h.*` 和 `env_h.left` 都能命中左路，普通创建时先登记的匹配项优先。

## 复跑与审计

使用 Python 3.10 或更高版本，从仓库根目录执行。真实运行需要 PATH 中的 Vivado 2023.2 xvlog、xelab、xsim 及附带的预编译 UVM 1.2。离线核对只需 Python 标准库。

```text
python labs/factorylab/run.py fac-type
python labs/factorylab/run.py fac-path
python labs/factorylab/run.py fac-order
python labs/factorylab/run.py all
python labs/factorylab/audit.py
python labs/factorylab/test_evidence.py
```

运行命令在 `.build` 下新建临时目录，依次编译、展开及仿真。一次调用只需要一个编译快照。不同用例和故障组均在各自的 XSim 进程中运行，命令行种子固定为 1，避免全局工厂登记状态互相污染。普通复跑把最近一次原始输出留在 `.build`。只检查归档可以使用 `run.py all --audit`。维护者需要重建全部六份归档时可用 `python labs/factorylab/run.py all --record`，核对完成才更新 `logs/` 和 `evidence.json`。

成功标记 `PASS <id> ... negative_control=detected` 要求正常组和故障组都满足预定的轨迹。正常组没有 UVM_ERROR，故障组恰有一次 FAC_CHECK。仅看 XSim 返回码无法区分这两组。日志保留工具命令、退出状态和 UVM 汇总，归一化了工作目录与库路径。预编译库产生一次 XSIM 43-4468 的 randc 位宽警告，当前实验不用随机化。组件名检查还会发出一条有关 DPI 的 UVM_INFO，本实验直接读取组件完整名。

## 读记录

- FAC_BEGIN 指出实际环境名、请求的原始类型及运行组别。
- FAC_RULE 在调用类型或实例替换接口后记录实参。它说明登记了什么，单靠这行无法证明规则命中。
- FAC_CREATE 直接记录组件的 get_full_name 和 get_type_name，以及这段测试台走的是工厂还是直接构造。控件高亮的规则由路径和登记顺序推演，已和实际类型核对。
- FAC_CALL 在 5、10、15 ns 依次通过基类句柄调用 apply_op，返回值按十进制记录。RESULT 是运行结果。最后由测试台检查是否符合预先写好的三路计划。
- 共用的 `src/fixture.sv` 第 6–44 行定义虚方法，第 64–87 行记录创建、登记和批量请求，第 93–106 行选择场景，第 108–129 行调用并检查。100 ns 内未能正常结束的运行会触发看门狗。

`audit.py` 根据题目规则和固定的操作数独立计算结果。它检查规则先后、组件路径、实际类型、调用时刻、输入、结果、源码摘要、三步命令、结束标记、诊断和报告计数。匹配模型只实现这三题用到的精确路径与末尾星号，不用于判断任意 UVM 规则链。`test_evidence.py` 在内存中构造对调规则顺序、修改实例名、结果、时间、额外报错和混合编译等损坏输入，验证审计会拒绝它们。

## 对照源码和项目

中文课程由平台编写。源码精读使用固定 [Accellera 2020.3.1 注册代理](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_registry.svh#L589-L633) 和 [实例优先级查找](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_factory.svh#L1807-L1847)。导读行号只适用于该版本，XSim 实际加载 UVM 1.2。

继续做岗位课 job-fac-review。真实项目 `labs/uvm/alu/tb/alu_classes/add_test.svh` 第 12–13 行先登记类型规则再创建环境。对照 `random_test.svh` 第 12 行和 `env.svh` 第 20 行，注意创建时传入的名字。最后到 `labs/uvm/logs/alu.log` 第 121、195 行核对 ALU_CHECK 的操作分布。原项目通过替换改变操作码生成方式，另外两题的实例规则为课堂扩展。
