# RTL 联合仿真实验

第一次练习建议从 UART 开始。在项目根目录打开 PowerShell，执行以下命令。

```powershell
python labs/rtl/run.py uart
python labs/rtl/mutation.py
```

第一条命令重新编译收发器并比较接收数据。第二条命令在独立临时副本里翻转接收字节的最低位，运行同一组 cocotb 用例。检查第二组结果时，先看上游用例，再看增强计分板为什么能抓出首字节的 00 → 01。负例单列，不计入正常回归的通过数。

## 可复查的结果

| 固定版本和完整日志 | 正常测试数 | 取证重点 |
|---|---:|---|
| [UART](https://github.com/alexforencich/verilog-uart/tree/1b867e53af738e4a8bc7c839ca2f1c07f40382dc) · [日志](logs/uart.log) · [故障注入](logs/mutation.log) | 6 | 2 个 MyHDL 入口，4 个 cocotb 用例。另对 64 组共 992 字节做独立比较。 |
| [Wishbone](https://github.com/alexforencich/verilog-wishbone/tree/d1fa24a0e5634160536c199eab42f1af720d14ff) · [日志](logs/wishbone.log) | 19 | 16 个 RTL 联合仿真，3 个模型测试。关注写入区两侧的哨兵值。 |
| [I²C](https://github.com/alexforencich/verilog-i2c/tree/a65be4045e898a52e791c6ee71f8f79a7cd2e129) · [日志](logs/i2c.log) | 9 | 8 个 RTL 联合仿真，1 个模型测试。追踪合法读末尾和未响应地址的两种 NACK。 |
| [LFSR](https://github.com/alexforencich/verilog-lfsr/tree/c1f86d036745935f3812ec6ddc7821c70ef4c9de) · [日志](logs/lfsr.log) | 63 | 15 个 MyHDL 入口，48 个 cocotb 参数化用例。检查 CRC 和单比特错误注入。 |

四个项目共 97 个测试，包含 41 个 MyHDL 驱动的 RTL 联合仿真、4 个独立模型测试和 52 个 cocotb 用例。每个 MyHDL 脚本可能含多组场景，表中只计一个入口。pytest 包装函数和被它启动的 cocotb 用例只计算后者。折叠重复统计后不存在按字节重复计数的情况。

```powershell
python labs/rtl/run.py wishbone
python labs/rtl/run.py i2c
python labs/rtl/run.py lfsr
python labs/rtl/stress.py
python labs/rtl/audit.py
```

所有复跑使用独立工作目录，在执行前核对每个源文件的 SHA-256。测试依次检查进程返回码、超时、诊断信息、实际场景输出、编译物与波形文件，以及适用的 pytest 和 cocotb XML 结果。复跑日志位于 `.runs/<项目名>.log`，MyHDL 的 RTL 仿真另存 `.runs/waves/<项目名>/*.lxt`，可用 GTKWave 查看。运行完成后临时工作目录自动释放。请避免同时重跑同名项目，以免覆盖其最新日志。

`audit.py` 只读取归档证据，可在无 WSL 的电脑上核对文件与记录。它不启动仿真。要验证本机编译、运行能力，请使用前面的 `run.py` 命令。

## 在新环境重建

已验证的基线为 Windows 上的 WSL2 Ubuntu-20.04 x86-64，Linux Python 3.8.10，Icarus 10.3，MyHDL 0.11.51，cocotb 1.9.2。Windows 入口需要 Python 3。Linux 侧需要 python3、pip、venv 模块、libpython3.8、gcc、dpkg-deb 和 curl。已有工作区首次使用时可直接复跑，无须重复安装。

```powershell
wsl.exe -d Ubuntu-20.04 -e bash -lc "bash labs/rtl/setup.sh"
python labs/rtl/run.py uart
```

安装脚本只在本目录建立环境。它从 Ubuntu 仓库获取固定版本 Icarus，按 Ubuntu 软件包索引的 SHA-256 核对后解包到 `.runtime`，在 `.venv` 内安装 [锁定依赖](requirements.txt)，再编译 MyHDL 的 VPI 模块。网络下载需要访问 Ubuntu 和 PyPI。已缓存全部依赖时支持离线重建。脚本不需要 sudo。原生 Ubuntu 20.04 可在项目根目录运行 `bash labs/rtl/setup.sh` 后使用 `python3 labs/rtl/run.py uart`。

## 收录与适配边界

- [sources.json](sources.json) 记录了 GitHub ZIP 注释中的提交号、下载时归档的摘要、每个原始文件的摘要。保留四套完整的 rtl 和 tb，以及上游提供的许可、作者列表、说明和 tox 配置。所有原始文件均在 vendor 中，按各仓库的 MIT 许可保留版权声明。未纳入开发板示例、外部工作流和构建产物。
- 各仓库的所有测试入口都已运行。UART、LFSR 的 tox 默认排除旧 MyHDL 测试，平台将这些测试另行逐个运行。结果仅说明固定版本和指定仿真环境下的测试通过，不代表所有参数、上板实现和未覆盖行为均已验证。
- I²C 原始 9 个测试通过，但在三个接口包装模块中，关闭的 FIFO 旁带输入使用未指定位宽的 0，Icarus 报告裁剪位宽。复跑使用的 [size_disabled_inputs](run.py) 仅在临时副本把这些 0 标明为 1 位或 8 位，日志逐项列出。功能逻辑、断言和预期值均未改动。
- I²C 主设备测试的第三个场景写入从设备 2，但第 349 行直接转储了从设备 1 的内存。上游第 353 行实际校验从设备 2，第四个场景再通过总线读回同一组数据。
- Wishbone 复用器的上游原始测试向两个从设备的同一偏移写相同字节。在临时副本中，[strengthen_wishbone_mux](run.py) 将第二组换为 A5 5A C3 3C，分别校验两次写入后的非目标 RAM。原始与增强版本的复用器测试均可通过 [稳定性检查](stress.py) 复跑。
- MyHDL 0.11.51 结束仿真时，会先关闭从 VVP 接收数据的管道。若 VVP 此时恰好写入，可能被 SIGPIPE 终止，留下空波形。[本地适配入口](myhdl_entry.py) 保留一份读端直到仿真进程结束，随后检查其退出码，并由主脚本检查每个新生成的波形与编译物均非空。上游源码及安装的 MyHDL 包都保持原样。
- 上游 UART 的 cocotb 测试主要检查队列排空，脚本额外按序核对每组内容。发送器与接收器分别作为顶层仿真。上游未覆盖的帧错误与溢出留作课后设计，不计作实测项目。
- UART、I²C、LFSR 作者已在原仓库说明后续维护移至 [Taxi](https://github.com/fpganinja/taxi)。这里选择固定版本是为了保留可复现实验。新设计选型前应另做评估。
