# 第一次搭一套 UVM 环境

先回答一个能用四笔操作验证的问题。给地址 1 写入 3C，再写地址 6，最后把地址 1 覆盖为 C3。怎样证明写另一个地址时没有破坏地址 1？怎样知道最后那笔读也确实经过了计分板？

本课把 [平台已收录的双口 RAM](../peripheral/README.md) 接入一套新的 UVM 教学测试台。设计采用 [Galeon12/Dual-Port-RAM-Controller 固定提交](https://github.com/Galeon12/Dual-Port-RAM-Controller/blob/d5a1ee7f30d06dfbb910a0aea5444253d8471245/rtl/simple_dual_port_ram.sv#L14-L23) 中的原始模块，保留 [MIT 许可](../peripheral/vendor/ram/LICENSE)。复跑直接读取 [原版 RTL](../peripheral/vendor/ram/rtl/simple_dual_port_ram.sv)。下面三个故障都只改变验证环境，未修改上游设计。这里新增的是课堂材料。

## 先跑一次

在平台根目录执行。查看归档只需 Python 3，复跑还需把 Vivado 2023.2 的 xvlog、xelab 和 xsim 加入 PATH。这里实际运行的是 XSim 随附的 UVM 1.2，站内 Accellera 2020.3.1 精读课用于查接口原理，行号不能互换。

```text
python labs/firstuvm/audit.py
python labs/firstuvm/test_evidence.py
python labs/firstuvm/run.py normal
python labs/firstuvm/run.py unwired
python labs/firstuvm/run.py early
python labs/firstuvm/run.py drop
python labs/firstuvm/run.py all
```

单组命令只接受四个固定场景，all 共用一次编译结果，分别启动四次仿真。正常组应出现 PASS，负例须准确捕获本组预设的问题才会出现 DETECTED。不能用进程退出码推断 UVM 是否报错。

## 按运行顺序读代码

从 [classroom.sv](src/classroom.sv) 开始。文件按类型依赖编写，执行入口在接近末尾的 top。先按下表读一次，再从第 1 行顺着读回去。

| 观察顺序 | 源码行 | 需要自己说明的事情 |
|---|---|---|
| 入口 | 182–195，4–9 | top 例化接口与 RAM。set 先登记虚接口句柄，再用 run_test 通过注册名找到 ram_test。valid 是观察标记，DUT 没有这个端口 |
| 创建 | 154–157，117–137 | test 创建 env，env 取回接口句柄，再创建定序器、驱动器、监视器、计分板四个直接子组件 |
| 连接 | 138–145 | driver 通过请求端口取事务，monitor 通过分析端口发观察结果。connect_phase 负责连线，稍后的 start_of_simulation_phase 读取端口数 |
| 发起 | 158–163，16–45 | 测试先升起 objection，让 run 阶段保持活动。每次 send 创建独立对象，start_item 和 finish_item 配合定序器交给驱动器 |
| 驱动 | 47–68 | get_next_item 取到请求，下降沿把字段赋给引脚。这里的 item_done 只承诺“已经驱动” |
| 采样 | 70–97，196–200 | 监视器独立读取信号并创建新对象。另有探针在上升沿后 1 ns 读原始引脚，帮助定位问题 |
| 比对 | 99–115 | 监视器的 ap.write 同步调用订阅者 write。先按实际写入更新参考数组，再比较可见的读数据。四态比较配合未知值检查 |
| 收尾 | 163–178 | 最后一次发布完成后放下 objection。check_phase 检查驱动、观察、比对和差异数量，不能只看 errors |

源码中有接口、模块、事务、序列和 UVM 组件等九个学习片段。事务与序列都是对象，不能把它们算成 env 的子组件。为了让第一条路径容易看清，本课的驱动器和监视器直接挂在 env 下。

## 四笔操作如何验算

每次驱动发生在下降沿，5 ns 后遇到上升沿。同步写使用非阻塞赋值，读口是组合输出。正常组在上升沿后 2 ns 采样并发布，独立引脚探针提前 1 ns 记录。表格里的地址是十进制，数据是十六进制。

| 笔 | 驱动时刻 | 操作 | 同拍读地址 | 沿后探针 | 正常比对 |
|---|---|---|---|---|---|
| 1 | 10 ns | 地址 1 写 3C | 1 | 16 ns 读 3C | 17 ns |
| 2 | 20 ns | 地址 6 写 A5 | 1 | 26 ns 读 3C | 27 ns |
| 3 | 30 ns | 地址 1 写 C3 | 1 | 36 ns 读 C3 | 37 ns |
| 4 | 40 ns | 不写 | 6 | 46 ns 读 A5 | 47 ns |

先从 [正常日志](logs/normal.log) 找第 3 笔。30 ns 驱动器设置 C3，35 ns 的上升沿写地址 1。36 ns 的 LAB_PIN 已经读到 C3，37 ns 的 LAB_MON 也应发布 C3。同一仿真时刻内，LAB_COMPARE 给出参考值和实测值。正常组的四次读都发生在对应地址已写入之后。

## 用三个故障逐个检查自己的判断

| 场景 | sent / samples / compared / errors | 首个关键证据 | 收尾证据 |
|---|---|---|---|
| [normal](logs/normal.log) | 4 / 4 / 4 / 0 | 连接数均为 1，末笔确有 LAB_COMPARE | 47 ns，UVM_ERROR 计数为 0 |
| [unwired](logs/unwired.log) | 4 / 4 / 0 / 0 | 0 ns 的 LAB_LINK 中 monitor=0 | 47 ns，MISSING_LINK |
| [early](logs/early.log) | 4 / 4 / 4 / 2 | 第 1 笔 17 ns 发布 xx，第 3 笔 37 ns 发布旧值 3C | 47 ns，READ_MISMATCH |
| [drop](logs/drop.log) | 4 / 3 / 3 / 0 | 40 ns 的 LAB_SEQ_END 后马上出现 LAB_DROP | 40 ns，MISSING_SAMPLE |

- **unwired** 保留监视器及其四次发布。未连接订阅者时，调用 ap.write 本身不会把数据送给计分板。先查 LAB_LINK，再查是否出现 LAB_COMPARE。
- **early** 在上升沿就读取旧输出，仍在 2 ns 后打印和发布。第一次同址读取时，存储单元尚未初始化，所以记录为 xx。第三次读到的是覆盖前的值。两次 bad=1 汇总成一条 UVM_ERROR。RESULT 的 errors 是逐笔差异数。
- **drop** 的序列在驱动末笔的 40 ns 返回。若随即释放 objection，观察线程等不到 45 ns 的上升沿。正常组第 3 次发布在 37 ns，第 4 次在 47 ns，所以 40 ns 开始等待下一次 published 能精确等待末笔。这个判断依赖本课的固定时序。若监视器可以提前发布或有多笔在途，应按已完成事务数量和身份判断排空，并设置超时。

## 自己重建后怎样验证

在独立练习目录中放入两份文件，文件名分别为 classroom.sv 和 simple_dual_port_ram.sv。先按上表重写正常路径，再和课堂代码比较。下列命令适用于重新搭建的正常版本。若沿用课堂参数读取逻辑，不传 CASE 会默认运行 normal。

```text
xvlog -sv -L uvm classroom.sv
xelab -L uvm top -s ram_lab -mt 4 -timescale 1ns/1ps
xsim ram_lab -R -sv_seed 1
```

先确认最后一笔 A5 经过了计分板。再试着断开一个分析连接，或者提前放下 objection。写下首次分歧的模块、时刻和信号。把“看到了四笔请求”和“比较过四次结果”分别记录。

## 归档边界

[manifest.json](manifest.json) 标出组件范围、学习步骤与关键证据。[evidence.json](evidence.json) 固定课堂源码、索引和日志摘要。[audit.py](audit.py) 还核对原始 RAM 与许可证，通过独立的 Python 字典推导写前、写后的值，核对观察记录、工具状态及 UVM 报告。[test_evidence.py](test_evidence.py) 在内存中改动记录，检查错误证据会被拒绝。

平台的运行脚本只编译两份固定摘要的源码。临时目录位于 .build，完整控制台输出由复跑保存到 .build 目录下的对应日志。归档中将临时路径和工具包绝对路径简化。XSim 2023.2 对预编译库产生一条 43-4468 RANDC 警告，本课没有执行随机化。维护者只有在准备更新全部归档时才使用 `python labs/firstuvm/run.py all --record`。

四笔定向激励用于检查测试台的组成与数据通路。没有穷举 RAM 地址或数据，也没有测试异步复位、多线程竞争或任意响应延时。
