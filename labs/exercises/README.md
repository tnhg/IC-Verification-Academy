# SystemVerilog 预测实验

[两道 SPI 实测题](MISO.md)使用已收录的原版从机和独立课堂测试台，涵盖高阻、二态转换和共享线路交接。

先读短程序，记下你认为会输出的数值，再运行一遍。看到差异时，先指出改变结果的那一行，再回看课程中的规则。每道题对应一个独立的仿真顶层，可以从任意一道开始。

在平台根目录使用 Python 3.10 和 Vivado 2023.2。复跑需要 PATH 中有 `xvlog`、`xelab`、`xsim`。只查验存档时无需安装仿真软件。

```powershell
python labs/exercises/run.py clock-step
python labs/exercises/run.py all
python labs/exercises/run.py all --audit
```

| 实验 ID | 读代码时先问自己 |
| --- | --- |
| nibble-order | 哪一段放到高四位？ |
| edge-count | 哪几个时钟上升沿同时看到有效和就绪？ |
| four-state | 未知位从哪一步开始消失？ |
| carry-width | 增加位宽的时机能改变结果吗？ |
| clock-step | 执行赋值的时刻和结果生效的时刻有什么区别？ |
| queue-order | 画出每一步之后的队首和队尾。 |
| task-args | 哪个参数直连调用者的变量？ |
| port-view | 哪行决定监视器是否采数据？ |
| handle-copy | 整段代码总共创建了几个对象？ |
| aligned-addr | 两组约束的交集是什么？ |
| score-drain | 没有比错，会不会仍然漏了一笔？ |
| cross-bins | 哪一种输入组合一直没出现？ |

每个 `src/*.sv` 都会复制到独立的临时目录再编译。普通复跑将完整输出留在 `.build/<id>.log`。页面展示 `logs/<id>.log` 的存档。程序会逐项检查源码摘要、编译与仿真命令、错误或警告、正常结束标记以及唯一一条 RESULT 输出。时序交换题还会检查更早的 EDGE 输出。PASS 表示实际结果与题目预期相符，其中 score-drain 刻意留下一个待核对事务。

## 再改一行试试

想试自己的输入时，可以把整个 exercises 文件夹复制到练习目录，再在副本里编辑。比如把 cross-bins 的最后一次 sample_pair(0, 1) 改成 sample_pair(1, 1)。先写下预测，再执行 `python run.py cross-bins`。若新结果与原来的预期不同，命令会明确列出实测值与原预期，日志中可以找到完整仿真输出。

课程维护者修订一道题后，先核对选项、解释和预期输出，再使用 `python run.py <id> --record` 重新运行。只有通过检查的运行才会替换该题归档。切勿将出现错误或警告的实验当作正常示例。
