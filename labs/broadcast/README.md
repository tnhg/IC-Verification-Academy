# 同一分析端口的两个订阅者

学习入口是 `#/lesson/uvm-analysis-alias`。这是一项平台自编的 UVM 课堂实验，只有一个 `uvm_analysis_port#(packet)` 和两个直接连接的 `uvm_analysis_imp`。没有硬件 DUT。每次广播都新建事务，发布者发出后不改写数据，编辑者和读者在同一次同步调用中先后进入。故障组故意违反订阅者只读约定。

## 先预测，再读实测

5 ns 时发布 A5，10 ns 时发布 3C。表内所有字节均为十六进制。读者在它的回调入口进行三种保存，1 ns 后才取出检查。

- `raw` 直接存入传进来的句柄。
- `child` 存入新建的信封，信封里的成员仍指向收到的对象。
- `snap` 为每次接收另建对象，调用 `copy(t)` 保存其字段。这里的 packet 只有一个 data，`do_copy` 见 [fanout.sv 第 12–17 行](fanout.sv)。有嵌套对象时要继续检查子对象的复制策略。

| 组别 | 编辑者在 write 内的动作 | 返回后发布者 | 编辑者先进入时 raw / child / snap | 读者先进入时 raw / child / snap |
|---|---|---|---|---|
| 正常 1 | `t=new()` 后向新对象写 E7 | A5 | A5 / A5 / A5 | A5 / A5 / A5 |
| 正常 2 | 复制到私有对象，再反转私有数据 | 3C | 3C / 3C / 3C | 3C / 3C / 3C |
| 故障 1 | 直接把共享数据 A5 取反 | 5A | 5A / 5A / 5A | 5A / 5A / A5 |
| 故障 2 | 先把共享数据 3C 取反，再令 t 指向新的 E7 | C3 | C3 / C3 / C3 | C3 / C3 / 3C |

[正常记录](logs/normal.log) 第 61–66 行的 `same=0 local=e7 published=a5` 表明重绑局部句柄只改了回调持有的变量。[故障记录](logs/fault.log) 第 71 行同样有 `same=0 local=e7`，发布者却已变成 C3。对照第 69–75 行可知，先写入原对象造成的变化不会被一次局部变量赋值撤销。

## 换序实验怎么读

保持编辑者先构造、读者后构造。`read_name=1` 表示把读者实例命名为 aa、编辑者命名为 zz。`read_wire=1` 表示先执行读者的 connect。每份文件由同一编译记录加四次独立 XSim 仿真拼成。行号对应本次归档。

| read_name | read_wire | 先调用 connect 的角色 | get_if(0) 实际角色 | 正常 FAN_LINK | 故障 FAN_LINK |
|---|---|---|---|---|---|
| 0 | 0 | 编辑者 | 编辑者 | 59 | 59 |
| 0 | 1 | 读者 | 编辑者 | 131 | 134 |
| 1 | 0 | 编辑者 | 读者 | 203 | 209 |
| 1 | 1 | 读者 | 读者 | 275 | 284 |

每组 `FAN_LINK` 都直接读取 `ap.size()` 和 `get_if(i).get_full_name()`。逐个核对 `FAN_IN`、`FAN_OUT`、`FAN_RETURN` 的时间与调用编号。所有回调和返回在同一仿真时刻完成。交换两条 connect 没有改变本配置中的回调次序，调换角色对应的实例名才改变了次序。即使读者先执行，单纯保存句柄仍然会受到后续写入影响。不能把改名或调换 connect 当成修复。

## 查证两套实现

- **实际执行**采用 Vivado Simulator 2023.2 SW Build 4029153，`-L uvm` 加载随附 UVM 1.2，`-sv_seed 1`。工具随附的 `data/system_verilog/uvm_1.2/xlnx_uvm_package.sv` 在第 22187–22195 行循环调用 `get_if(i)` 与 `tif.write(t)`。第 22199–22203 行的 imp 把同一个输入参数传给组件。第 21342 行的实现列表使用字符串键，第 21464 行记录提供端，第 21626–21643 行按完整名称收集实现，第 21663–21678 行按索引遍历读取。此次查阅的文件 SHA-256 是 `a117505a19dc293aa07bad6ec64e38e8e16f22992e458c24cd60e66f67b3b11b`，本实验不重分发该工具包。
- **源码精读**使用 [Accellera 2020.3.1](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/tlm1/uvm_analysis_port.svh#L83-L134)。第 109–110 行写明订阅端不得修改传入内容，第 131–133 行转交给组件。结合 [uvm_port_base.svh 第 841–932 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_port_base.svh#L841-L932) 读名字与解析列表。这个脚本没有运行 2020.3.1，也不假定任意仿真器和拓扑都提供相同的回调顺序。
- **项目衔接**使用 [SPI 工程固定提交](https://github.com/VladimirB5/uvm_vivado_test/tree/0a69f6e33df5a910764c06a2ea206d08a050562b)。[监视器](../uvm/spi/TB/gpio/gpio_monitor.sv) 第 36–43 行每次创建并发布 GPIO 事务。[base_test](../uvm/spi/TB/tests/base_test.sv) 第 30–31 行接到两个接收端。[记分板](../uvm/spi/TB/spi_gpio_scoreboard.sv) 第 39–46 行在输出变化时将 pkt 本身送入 FIFO。[预测器](../uvm/spi/TB/spi/RAL/gpio2reg_predictor.sv) 第 74–84 行在输入变化时创建新记录。本次刻意的改写只在课堂实验，不能据此判定上游项目存在同一问题。

## 重跑和审计

在平台根目录执行。仿真需要 PATH 上的 xvlog、xelab 和 xsim。只看归档和验证损坏样本时无需模拟器或网络。

```text
python -B labs/broadcast/audit.py
python -B labs/broadcast/test_evidence.py
python -B labs/broadcast/run.py broadcast-alias
python -B labs/broadcast/audit.py --fresh
```

每次运行在私有目录重新编译一次，依次启动四组正常、四组故障。每次仿真发送两笔，均结束于 11 ns。共 16 次发布、32 条回调。编译保留 XSim 对预编译库内 RANDC 宽度的工具警告，实验使用固定数据，无随机器。每次仿真要求退出码为 0，UVM_WARNING、UVM_FATAL 均为 0。正常组没有 UVM_ERROR。每个故障用例都要求在 6 ns、11 ns 分别检出一次 READ_ONLY。重复的 RESULT 行分别归属于不同拓扑。读到 PASS 意味着回放符合正常或注错预期。

[audit.py](audit.py) 以独立的句柄关系和动作模型重算顺序、调用时刻、读取值、返回值、别名与快照。两份归档须使用同一构建记录。`test_evidence.py` 在不检查归档哈希的临时副本中拒绝 78 种篡改。`--fresh` 读取 `.runs`，不会重写 `logs` 和 `evidence.json`。
