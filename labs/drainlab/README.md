# 放下 objection 之后，末笔还能比较吗

本模块用三个 UVM 课堂实验展示排空时间、父子传播和新的申请如何改变运行阶段的结束时刻。实验按计划发出 0x35，后两题再发 0x6C。另一条线程独立安排返回值，并从期望队列逐笔取出比较。UVM 若提前结束 run_phase，这条线程也会停止。随后 check_phase 仍可核对已发、已比、待比和错误数。

这是平台自编的教学测试台。没有连接硬件 DUT，不纳入外部项目总数。定时响应仅为演示可观测的尾部延迟，不能用来给实际 FIFO 指定等待时长。

## 先做预测

1. 在 `src/drn-*.sv` 中找出每次申请和释放用的组件。A、B 是兄弟，uvm_test_top 是它们的父测试组件。
2. 从每个对象的累计计数降到零开始计时。子层等待及其回调完成后，释放才继续传给父层。画出两路等待区间。
3. 在图上标出计划观察的时间。只有在运行阶段内执行了 observe，才有相应 DRN_CHECK。最后用正常组和故障组的实测记录核对。

|练习|唯一改动|正常组|故障组|
|---|---|---|---|
|drn-path|把 8 ns 等待从实际持有者 A 移到空闲的 B|10 ns 比较，12 ns 收尾|4 ns 收尾，0 次比较|
|drn-overlap|去掉父组件的 4 ns 等待|9、14 ns 比较，16 ns 收尾|仅 9 ns 比较，12 ns 收尾|
|drn-rearm|第二次申请和释放从 A 改到父测试组件|6、17 ns 比较，18 ns 收尾|仅 6 ns 比较，12 ns 收尾|

第二题中 B 后释放却先回调。B 在 7 + 4 = 11 ns、A 在 4 + 8 = 12 ns 回调。此时记录的 parent_total 依次为 2 和 1，均为向上传递前的读数。父层的等待从 12 ns 开始。

第三题中 A 的第一轮等待原定在 12 ns 结束。正常组 9 ns 用 A 再次申请，取消了 A 的旧等待，10 ns 再次释放，重新等满 8 ns。故障组只改变父测试组件自己的持有数，A 的等待仍在 12 ns 结束。正常组的撤销过程根据源码与时间间隔推断，归档直接记录的是持有者、计数和回调。

## 复跑与离线核对

使用 Python 3.10 或更高版本。从仓库根目录执行。前三条各执行一组正常和故障仿真，第四条一次编译、展开后执行全部六条。真实仿真需要 PATH 中的 Vivado 2023.2 xvlog、xelab、xsim 以及预编译 UVM 1.2。最后两条只依赖 Python 标准库和本地归档。

```text
python labs/drainlab/run.py drn-path
python labs/drainlab/run.py drn-overlap
python labs/drainlab/run.py drn-rearm
python labs/drainlab/run.py all
python labs/drainlab/audit.py
python labs/drainlab/test_evidence.py
```

普通复跑在 `.build` 下使用隔离临时目录，各组各自启动 XSim 进程。命令行种子固定为 1，最近一次运行的输出留在 `.build`。可用 `run.py all --audit` 复核归档。仅当维护者需要更新整套日志时才执行 `python labs/drainlab/run.py all --record`，六份证据全部通过后才写入 logs 和 evidence.json。

命令行的 `PASS <id> ... negative_control=detected` 表示正、反两组轨迹都达到教学要求。故障组必须保留一笔未比较的期望，并恰好报告一次 DRAIN_CHECK 错误。其 wrong=0 只反映已经比较的部分。不能用工具退出码 0 或出现 TEST_DONE 替代这项检查。共用测试台有 60 ns 看门狗，任何超时都会被审计拒绝。

## 查证据

- `src/fixture.sv` 第 90–101 行取得运行阶段的 objection 对象，选择场景。第 41–45 行以当前模块时间单位配置时长。当前环境模块的单位为 1 ns，精度为 1 ps。DRN 记录中的 ns=12 对应 UVM 报告的 @ 12000。不能直接把报告数值 12000 当作此模块中的 12 ns 传入。换工具或库时应重新对照实际回调时刻。
- 第 47–66 行，DRN_EDGE 按实际申请和释放记录 A、B 以及父测试组件自己的来源计数，total 是父组件累计计数。两者受延迟传播影响，某一时刻不能机械地把三个来源数相加。
- 第 12–17、79–84 行，DRN_ALL 和 DRN_TOP 来自子组件和测试组件的 all_dropped。DRN_TOP 的 TOP 是课堂测试组件 uvm_test_top，框架还有更高一级的根对象。
- 第 54–77 行，DRN_SEND 与 DRN_CHECK 分开记录入队和数值比较。第 103–109 行在 check_phase 核对计划笔数和剩余队列。网页时间线对齐两份日志，时刻没有记录时保持空缺。
- `audit.py` 使用独立的逐纳秒模型重算来源、等待截止、撤销、父层累计、回调顺序和比较队列。只实现本实验中的两个叶子节点、一个父层、无耗时回调和固定计划。另查源码摘要、命令、种子、退出状态、汇总、错误原文、编译一致性和归档摘要。测试覆盖 377 组内存中的日志删改、重排、跨组混配等损坏输入。

XSim 对预编译库发出一条 XSIM 43-4468 的 randc 位宽警告，当前实验不依赖随机化。组件名称检查另有一条关于 DPI 的 UVM_INFO。归档保留这些诊断，并统一工作目录和预编译库路径。

## 对照源码和工程

中文课程和夹具由平台编写。源码导读采用固定的 Accellera 2020.3.1 [对象与时长](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_objection.svh#L929-L950)、[等待及向上传递](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_objection.svh#L859-L913)、[重新申请与差额](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/base/uvm_objection.svh#L449-L496)。精读行号仅对应此提交。仿真执行 XSim 预编译 UVM 1.2。

配套岗位课 job-drain-review 使用真实项目 `labs/uvm/async/tb/uvm/fifo_tests.svh` 第 37–63 行。该测试等待记分板 pending 归零，有限时保护，然后在 drop 之前另等 200 ns。项目探针 `labs/uvm/checks/async.sv` 第 17 行的 drain 指读端观察到空标志由 0 变 1 的次数。把它与 UVM 排空时间和已比对笔数分开记录。
