# MESI 单行权限与形式验证

[源库固定提交](https://github.com/nimishadeepak10/mesi-cache-coherence-verification/tree/2a06a8d2186392b827b8d814404fe2fa47224d5d) · [MIT 许可与原作者](vendor/mesi/LICENSE) · [11 个原始文件的摘要](source.json) · [上游验证计划](vendor/mesi/docs/verification_plan.md)

先只看一条缓存行。I 为无效，S 为共享，E 为独占且未修改，M 为已修改且独占。日志中的 IMI 按 C0、C1、C2 顺序显示。三位请求掩码 rd、wr、BusRd、BusRdX 则按二进制从高到低显示，最右一位是 C0。rd=110 表示 C1 和 C2 同时读。

## 运行

离线复核只用 Python 3.8 及以上版本，不启动仿真器。从平台根目录运行。

```text
python -B labs/mesi/audit.py
```

实跑环境为 Windows 上的 WSL Ubuntu-20.04，或相应的 Linux x86-64。需要 Python 3、make、dpkg-deb、curl、tar 及基本 shell 工具。首次准备下列缓存需要联网。已有缓存可直接运行后两条。直接使用 Linux 时，第一条写成 bash labs/newrtl/setup.sh。

```text
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
python labs/apbtimer/extras.py
python labs/mesi/runtime.py
python labs/mesi/run.py mesi
python labs/mesi/run.py mesi --fault
```

[既有 newrtl 缓存](../newrtl/setup.sh) 提供 Icarus Verilog 12.0 和 Python 3.11.13。[apbtimer 私有工具](../apbtimer/extras.py) 按 [固定软件包清单](../apbtimer/packages.json) 展开 Yosys 0.52，包括 yosys-smtbmc。外层 Python 运行脚本可用 Ubuntu 自带的 3.8。SymbiYosys 和 SMT 驱动器实际使用上述 Python 3.11。

[本项目工具脚本](runtime.py) 另按固定字节数和 SHA-256 下载 [SymbiYosys v0.52](https://github.com/YosysHQ/sby/tree/1b36b27d90c99f4bd8c732532ccd88e361d5b5d9)、[Click 8.1.8](https://pypi.org/project/click/8.1.8/) 和 [Yices 2.8.0](https://github.com/SRI-CSL/yices2/releases/tag/yices-2.8.0) 的 Linux x86-64 static-gmp 压缩包到 .runs/packages。运行时只在随机 /tmp 子目录内准备工具，使用私有前缀安装 SBY，只取该 solver 包中的 yices-smt2。未改动系统 PATH 或全局依赖。默认 smtbmc 使用 Yices，未改上游引擎。自动化时先检查缓存准备是否成功。

## 四项原版任务

正常入口从 [vendor/mesi](vendor/mesi) 的原始 11 个文件创建临时副本，在 formal/ 中逐条执行 sby -f，分别使用下表的完整文件名。所有命令均在 [formal.log](logs/formal.log) 中保留标准输出、错误输出与原始退出值。项目卡片按这四次原版任务计数。

| 配置文件 | 实际结果 |
| --- | --- |
| mesi_line.sby | 单缓存 1 条断言，基础情形 0 至 19 步和时间归纳均成功 |
| mesi_line_cover.sby | 单缓存 3 个覆盖实例命中，3 条 VCD |
| mesi_multi_cache.sby | 三缓存 25 条断言，基础情形 0 至 19 步和时间归纳均成功 |
| mesi_multi_cache_cover.sby | 三缓存 19 个覆盖实例命中，17 条 VCD |

证明模式要求基础检查与归纳步骤分别成功，才能把结论扩展到任意长度的合法执行。覆盖模式在最多 30 步内寻找至少一条路径。原 README 中个别行仍写 8 个覆盖目标，实际 RTL 包含 C1 至 C9，前 5 类分别对三份缓存展开，后 4 类为全局场景，共 19 个实例。同一条轨迹可能同时满足多个实例。

[单缓存](vendor/mesi/rtl/mesi_line.v) 只有二位编码范围检查。四个编码在二值模型中都合法，所以这项证明很弱。它也没有其他持有者输入，读缺失总进入 E。[多缓存模型](vendor/mesi/rtl/mesi_multi_cache.v) 的 P1 三个实例同样恒真。其余 22 个实例检查独占权限、多个 M 互斥、读缺失分类、写入、无效化、远端读降级和无总线升级。使用立即断言与 $past，依赖连续两个非复位采样点检查下一状态。

## 假设和独立检查

- 初始时假设 rst_n=0。后续允许再次复位。首次解除复位时 $past(rst_n) 尚未为真。场景验证要检查当前与前一采样点是否同时有效。
- A1 要求每份缓存同一周期不同时读写。A2 约束真实总线请求和 E/M 静默写的并集至多有一位有效。命中读可以并行。它假设冲突已经被外部环境排除，没有实现或证明仲裁公平性。
- A2 引用了 DUT 产生的总线信号。为了防止错误的 DUT 自行缩小输入空间，[独立模型](oracle.py) 按 CPU 请求与预期状态计算竞争者，每次写或 I 态读都计一次，其余命中读不占用。遍历每个可达状态的全部 64 种三缓存请求组合，按照独立判据选出 141 条合法边。每条边都先复位，再从引脚走最短前缀到原状态。单缓存另测 4 个状态、每个 9 种合法本地和侦听组合，共 36 条。没有强制任何内部状态。
- [仿真探针](probe.sv) 在上升沿前检查当前状态与总线请求，在沿后 1 ns 检查下一状态。EDGE 记录是从复位独立重建的各条边，不能把相邻行当成连续时钟。TRACE、AFTER 才描述连续时间线。低有效异步复位在采样前已生效。
- [补充覆盖](activation.svh) 插入另一套临时副本，只加 cover，不添加假设。每份缓存核对两种读缺失、四种写入来源状态、四种被无效化来源状态、两种独占读降级，共 36 个具名触发条件。上游 19 个实例仍然保留，总计 55 个覆盖实例命中，32 条 VCD。通过每个条件的波形并不能保证所有可能条件组合均已覆盖。

## 从一次错误找到两条失效性质

[原版核心](vendor/mesi/rtl/mesi_cache_core.v) 收到其他缓存的 BusRd 时，应把 M 降为 S。负控只在临时副本将此分支改成保持 M。请求、复位和原有断言均未改动。

1. [正常覆盖见证](logs/ownership.vcd) 中 C0 先写，再由 C1 读，得到 SSI。[故障反例](logs/counterexample.vcd) 中 C1 先写，再由 C1 命中读、C2 缺失读，出现 IMS。这两条形式轨迹由求解器独立构造，不能直接按编号当作同一激励。
2. [故障形式日志](logs/formal.fault.log) 显示第 3 步已出现非法状态。第 4 步才报告 P2 与 P8。P2 要求有独占写者时其余副本全部无效，P8 要求远端读使 E/M 降级。此时仍只有一个 M，所以单独检查 P3 不够。第 4 步的 VCD 已显示下一次复位，报错对应前一采样点，末尾只有时钟的标记不算新的数据。
3. [正常](logs/mesi.log) 和 [故障](logs/mesi.fault.log) 两份独立仿真使用相同的输入脚本。开头复用反例实际输入，后续正常版还覆盖三路共享、并行读、远端写失效及本地静默升级。编号 2 的沿后就能直接观测 ISS 与 IMS 的差异，故障仿真在这里停止。形式步号和仿真拍号各自计数，不能用 VCD 显示刻度推断实际时钟频率。
4. 负例必须同时满足原始 SBY 返回 2、失败发生在基础情形、有两条指定断言及真实反例、vvp 返回 1 且报 NEXT_STATE。只有检测完整时外层命令才返回 0。其他失败均不能算成功。

## 证据范围

新结果写入 .runs/，保留的 [原版及补充归档](logs/formal.zip) 与 [负控归档](logs/formal.fault.zip) 是本机原始产物的选集，包含有效配置、构建使用的 RTL、SMT2、状态、应用与引擎日志、VCD 等，不含求解器二进制。[离线审核](formal.py) 检查原始 RTL、约束与性质个数、归纳与基础情形的独立结果，并从所有 VCD 的顶层实际采样值核对覆盖条件和反例。重复运行允许临时路径、用时和 ZIP 时间戳变化。证据摘要与页面回放绑定本次归档。

范围只含一条共享缓存行的权限状态，没有地址、真实数据、不同缓存行、回写数据通路、延迟总线、仲裁器或完整一致性系统。无效化断言只能说明权限失效，不能证明真实数据没有陈旧值。形式模型按二值语义处理，不能验证 X/Z 传播或模拟电路特性。Icarus 比较使用四态严格不等，但本次激励仅含定义好的 0/1，未完成未知态传播验证。
