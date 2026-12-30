# 在 4×4 矩阵阵列里验证反压和舍入（教学修订版）

实验取自 Smit Arekar 的 [systolic-mm-accelerator 固定提交](https://github.com/smitarekar/systolic-mm-accelerator/tree/41093bbac7b02faaea26323b4d356cfc314883a3)。[MIT 许可](vendor/systolic/LICENSE)和原作者声明随源码保留。阵列包含 16 个乘加单元，采用 16 位有符号 Q8.8 输入、34 位累加和以及三路 AXI4-Stream 风格接口。**收录的是修订版。** 上游原版虽然通过其全部测试，在负数恰好为半个单位时却偏离了[舍入规格](vendor/systolic/README.md#L176)。原始文件只读保留，修订只应用于临时教学副本。

## 运行

在项目根目录打开 PowerShell。当前工作区已配置独立运行环境。

```powershell
python labs/newrtl/run.py systolic
python labs/newrtl/run.py systolic --upstream
python labs/newrtl/run.py systolic --fault
python labs/newrtl/audit.py
```

每次仿真都从[校验过的源码](source.json)重新编译，在 `.runs` 下使用独立临时目录。最新结果写入 `.runs` 下对应的日志。[修订版归档](logs/systolic.log)、[上游原始行为归档](logs/systolic.upstream.log)与[注错归档](logs/systolic.fault.log)不会被重跑覆盖。离线审计会核对源码与[证据摘要](evidence.json)，复查每行数据、握手周期、XML 用例名和失败原因。

新检出的工作区先执行下列命令。需要 WSL 的 Ubuntu-20.04 x86-64 发行版，已有 Python 3、make、curl、tar、libreadline.so.8 和 libzstd.so.1。安装器在本目录的 `.runtime` 和 `.cache` 下准备依赖。它会核验 [Icarus 12.0](https://anaconda.org/conda-forge/iverilog)、配套 C++ 运行库、[独立 CPython 3.11.13](https://github.com/astral-sh/python-build-standalone/releases/tag/20250918) 与 [Python 依赖](requirements.txt) 的 SHA-256。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
```

## 怎样读回归结果

| 数量 | 用例 | 观察点 |
|---|---|---|
| 3 | 上游 Makefile 的 pe、pe_array、systolic_array | 分别执行 9、11、34 项检查，含权重装载、单次乘加、延迟、饱和和停顿。 |
| 3 | 上游 cocotb 的定向矩阵、随机矩阵、饱和压力测试 | 后两项各跑 20、10 轮，种子为 1234 和 5678，逐元素比较整数结果。 |
| 1 | 平台新增 FREEZE | 12 行唯一标签，1 个输入空拍，首行停 5 拍、末行停 2 拍。恢复后还要检查是否丢失、重复或提前结束。 |
| 1 | 平台新增 TIES | 用 12 个手算结果检查正负中点及邻近数值，再直接调用量化函数检查 4 个饱和边界。 |

修订版共 8 个正常用例。上游 `model/golden_model.py` 的自检、[16 个模型边界值](rounding.py)、原版对照和故障注入都单列。上游 Verilog 测试台即使比较失败也可能正常退出，因此启动器还核对每组的精确通过标记和检查数量。cocotb 必须同时满足 XML 名单、正仿真时间、逐组结果和汇总计数。

## 用三段日志还原硬件行为

1. 第 0 拍第一行送入阵列，结果在第 7 拍有效。此时下游连续五拍未就绪，`pipe_en` 拉低，数据和控制位全部冻结。直到第 12 拍首行才完成传输。第 3 拍的输入空拍对应第 15 拍的输出空拍。
2. 搜索 `out=11`。第 24、25、26 拍的输出数据都是 `030c020c010c000c`，末拍标记保持为 1。只有第 26 拍真正成交。TVALID 计数为 19，握手计数为 12。
3. 运行注错命令，临时副本仅把流式阶段的 `pipe_en` 固定为 1。第 7 拍下游未就绪，第 8 拍的数据却已从 `0301020101010001` 变为 `0302020201020002`。[补充测试台](stream_checks.sv)在下一次握手之前就会报错。启动器只认可规定的首个错误、时间、期望值、实测值与仿真器退出状态。

## 容易漏掉的舍入边界

预量化整数为 `wide` 时，[上游 RTL](vendor/systolic/rtl/systolic_array.v) 和 [Python 模型](vendor/systolic/model/golden_model.py) 都先加 128，再右移 8 位并饱和到 −32768 至 32767。它们都将中点向正无穷舍入。上游 README 第 176 行却要求中点远离零，所以单纯让模型和硬件互相比较会漏掉错误。将对角线原始权重设为 1，便可直接把输入当作预量化整数。按最低位通道优先读取。

| 输入 | 上游实测 | 修订版实测 |
|---|---|---|
| −129、−128、−127、127 | −1、0、0、0 | −1、−1、0、0 |
| 128、129、−384、384 | 1、1、−1、2 | 1、1、−2、2 |
| −385、−383、383、385 | −2、−1、1、2 | −2、−1、1、2 |

在 [run.py](run.py) 的 `correct_rounding` 中，RTL 先把 34 位数符号扩展至 35 位，避免最大值再加 128 时溢出。负数加 127，非负数加 128，最后算术右移 8 位并饱和。独立的 Python 模型则对绝对值进行整数除法舍入，再恢复原符号。两者均重新跑完上游所有测试。`--upstream` 保留原始运算，复现两处偏差才报告 OBSERVED。这里的成功表示复现了问题，原版没有按修订版的口径记入项目数或通过数。

## 版本与范围

本地包含全部 RTL、Verilog 测试台、Makefile、cocotb 驱动、测试入口、NumPy 模型、原始 README 和许可证。未收录图表生成工具、图片和仓库管理配置。压缩包摘要对应 [GitHub 固定 SHA 的 ZIP](https://codeload.github.com/smitarekar/systolic-mm-accelerator/zip/41093bbac7b02faaea26323b4d356cfc314883a3)。

采用 Icarus 12.0、cocotb 2.0.1 和 NumPy 1.26.4。旧版 Icarus 11 在 cocotb 枚举顶层实例时会发出警告，12.0 支持相应的 [VPI 枚举](https://github.com/steveicarus/iverilog/blob/v12_0/vvp/vpi_priv.cc#L1258-L1270)。两版都在临时目录执行原始 Makefile、模型自检和上游 runner。入口仅将弃用的 `verilog_sources=sources` 改为 `sources=sources`。编译文件列表、上游测试、断言和随机种子保持原样。每轮重新构建，给临时输入文件设置统一的过去时间，避免 Windows 共享盘和 WSL 的时钟差触发 make 时间警告。

日志的版本自检显示 Python 3.11.13。若在 GPI 的启动信息中看到 3.11.9，那是 cocotb 预编译库内嵌的构建版本。启动器指定了同一独立环境里的 `bin/python3` 和 `lib/libpython3.11.so.1.0`。pytest 是增强断言提示的可选依赖，三个 cocotb 用例直接由上游 runner 收集。

默认设计仅在复位后装载一组权重，装载完成后持续接收激活行。上游 cocotb 收集器按 TVALID 采样，适用于它始终把 TREADY 置高的三个用例。平台额外使用独立的 SystemVerilog 测试台检查反压。此次只验证默认 N=4 与合法输入，未穷举全部数值和停顿序列，也未验证物理时序、综合与完整协议合规性。
