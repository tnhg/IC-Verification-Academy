# CORDIC 流水线验证实验

原项目由 Tomer Harari 发布，采用 [MIT 许可](vendor/cordic/LICENSE)。[固定提交](https://github.com/Tomer-Harari/cordic-core/tree/ec4f2e3bffd3a69d5e84494df92bf07abb839df9) 包含一条 14 级迭代加 1 级预处理的 SystemVerilog 流水线。模式 0 旋转输入向量，模式 1 计算向量的长度和角度。

## 重跑与读日志

在项目根目录的 PowerShell 运行。当前工作区已配置本地环境。

```powershell
python labs/bonus/run.py cordic
python labs/bonus/run.py cordic --fault
python labs/bonus/audit.py
```

前两条命令在独立临时目录重新编译仿真，输出到 `labs/bonus/.runs`。第三条仅离线核对 [源码摘要](source.json)、[归档摘要](evidence.json)、[正常结果](logs/cordic.log) 与 [故障注入结果](logs/cordic.fault.log)。负例单列，不计入 11 个正常测试。

| 验证点 | 如何复查 |
|---|---|
| 混合模式逐位一致 | 上游每个种子给 300 笔交错操作，观察输出顺序及反压期间的稳定性。 |
| 正弦与余弦精度 | 每轮取 256 个角度样本，比对理想幅度 16384 下的数学结果，最大允许误差为 8 个输出最低位单位。 |
| 向量求角与幅值 | 每轮取 150 组长度大于 2000 的随机向量，补偿增益后幅值允许误差为 4 或幅值的 0.1% 中较大者。角度误差上限为 6 个二进制角度单位。 |
| 边界与反压 | 新增的 [定向测试](lab_checks.py) 检查 12 个角度和 8 个极值向量。第 0 拍接收输入，第 15 到 22 拍施加反压，第一笔输出在第 23 拍完成握手。 |
| 满流水线复位 | 在有效输出被阻塞时拉低异步复位，检查输出立即清空、15 笔旧数据全部丢弃、恢复后首个新事务第 15 拍完成握手。 |

上游三个测试按 [CI 配置](vendor/cordic/.github/workflows/ci.yml) 分别使用基准种子 0、7、42，合计 9 次。自编两个定向用例各运行一次。所有结果同时核对 XML 中的测试名称、仿真时间、失败和跳过标记，以及终端汇总。故障注入只在临时副本中翻转 x_out 的最低位。只有首笔比较准确报告 −16387 与 −16388 的差异，且 XML 记录唯一失败，才能通过负例验收。

## 适配和范围

- 本地保留完整的 rtl、tb、model、CI 配置、README 与许可。未包含综合报告、图片和绘图工具。正常运行时 RTL、参考模型与测试断言保持原始字节。
- 原入口使用 cocotb 2 的 Python runner。教学环境为 WSL Ubuntu 20.04、Python 3.8、cocotb 1.9.2。[本地启动器](run.py) 直接调用 Icarus VPI，将临时副本中 Clock 的 unit 参数名换成 units，周期保持 10 ns。未放宽任何阈值。
- 此实验使用独立的 Icarus 11.0 支持 always_ff。它与 RTL 实验共享 Python 虚拟环境，编译物、工作目录和仿真器文件分开。在新工作区先运行下列环境安装命令。安装过程核对 [Debian 软件包摘要](https://packages.debian.org/bullseye/amd64/iverilog/download)，仅在工作区解包。
- 实测覆盖默认 ITER=14 的功能回归。上述精度是给定样本集的验收门槛。没有对全部可能输入做穷举，也没有将上游的综合、时序和 lint 数据当作本机实测结果。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash -lc "bash labs/rtl/setup.sh"
wsl.exe -d Ubuntu-20.04 -e bash -lc "bash labs/bonus/setup.sh"
```
