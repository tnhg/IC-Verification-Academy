# UVM 对象快照实验

本实验是平台自编的课堂代码预测题，使用 XSim 2023.2 随工具提供的 UVM 1.2。实验没有 RTL 或外部开源 DUT，考察对象复制、订阅器保存历史和比较结果的关系。源码精读另用 [Accellera uvm-core 2020.3.1](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544)。两份库的内部调用和行号不能混用。

## 如何运行

进入本目录，在 PATH 中可用 xvlog、xelab 和 xsim 时执行以下命令。

```text
python run.py object-snapshot
python audit.py
```

第一条命令在独立临时目录中编译一次，固定仿真种子 1，从同一快照分别启动正常和注错两次仿真。两组原始输出写入本地 .build，随课日志不变。第二条命令离线检查 logs 中的两份实测证据。若有意刷新证据，执行 `python run.py object-snapshot --record`。只有两个结果都符合预期，才会更新归档。出现 `PASS object-snapshot` 意味着正常组正确、注错组被预定检查检出。

## 先读三条观测，再读钩子

源文件为 [object-snapshot.sv](src/object-snapshot.sv)。对象 frame 的父类 header 维护 tag，子类自己维护 addr 和嵌套对象 payload，后者保存一个 8 位 data。课堂约定 payload 始终有效。数据与地址均按十六进制显示。

| 观察点 | [正常组](logs/object-snapshot.log) | [故障组](logs/object-snapshot-fault.log) |
| --- | --- | --- |
| 0 ns 复制到名为 archive 的现有对象 | 与 monitor 同值，名字保留 | 同样通过初次比较 |
| 0 ns 工厂创建与实例克隆 | replacement 和 frame，子对象不同 | 类型相同，子对象共享 |
| 1 ns 只修改源数据 | 归档为 11，当前为 22，比较失败 | 两者都为 22，比较意外通过 |
| 1 ns 第二次发布结束 | 原句柄队列 22/22，快照 11/22 | 两个队列都是 22/22 |
| 2 ns 对照错误地址和数据 | 检出两处差异，只展示一条明细 | 同左 |
| 2 ns 再与第二份快照比较 | 相等，本轮差异数 0 | 同左 |
| 2 ns 最终检查 | UVM_ERROR 为 0 | 唯一 UVM_ERROR 为 [SNAPSHOT] |

第 90–98 行的 write 同时保留原引用和独立快照以便对照。实验专门让发布者复用对象。两个订阅结果都指向同一源数据的风险取决于写入方和读取方的约定。实际工程可要求监视器每次新建事务并且发布后不再修改，也可以由需要长期保存的接收端复制。不要让某个订阅器改写收到的对象。

第 57–63 行是唯一受 +FAULT 控制的分支。故障组只复制 payload 句柄。正常组通过新建对象和 copy 进行独立保存。发布后立刻做一次 compare 无法检出共享，必须继续改变原对象，再读早先记录。独立检查直接对照十六进制 11 和 22，也核对两份快照的嵌套对象身份，避免拿两个同时被污染的值互相证明。

第 159–166 行故意制造两个字段错误来校准检查器。用 UVM 1.2 的 cmp.show_max 和 cmp.result 观察每轮比较。精读版中对应的访问函数有 set_show_max 和 get_result。正常组出现的 [MISCMP] 信息含有预期的差异和汇总。脚本核对返回值、计数、报告时刻与具体字段，不能只搜索 UVM_ERROR 或只看进程退出码。

## 日志核查边界

audit.py 用固定输入独立推导观测表，同时检查 SV 文件摘要、编译与仿真命令、UVM 版本、种子和受控参数、两笔投递、每条字段差异与汇总、唯一故障编号、结束时刻和 UVM 严重级别计数。日志保留 XSim 对预编译 xlnx_uvm_package.sv 的 XSIM 43-4468 提醒，表示工具把库中宽于 8 位的 randc 当作 rand。实验没有随机化调用，也不检查 randc 行为。除此之外的工具警告会使审计失败。

## 对应源码精读

- uvm-object-copy 对应 [uvm_copier.svh 第 86–112 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_copier.svh#L86-L112)。
- uvm-object-compare 对应 [uvm_comparer.svh 第 461–494 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_comparer.svh#L461-L494)。
- uvm-object-create 对应 [uvm_object_defines.svh 第 525–531 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/macros/uvm_object_defines.svh#L525-L531)。
- uvm-object-mismatch 对应 [uvm_comparer.svh 第 568–578 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_comparer.svh#L568-L578)。
