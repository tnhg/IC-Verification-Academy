# 第 27 轮 · 数码管、键盘扫描与 SPI 从机

2026-12-30 按本机归档日期记录。以完整数字验证为准入范围。[SPI 从机](../../labs/spislave/README.md)通过本轮审核。七段显示计数器保留为筛选反例，未计入正式项目、测试总数或课程成绩。

## 可复核的检索口径

| 来源 | 实际记录 | 结果 |
|---|---|---|
| [GitHub 检索](spislave-search.json) | 58 个不同查询，每个最多取首页 30 个名字。共 412 条返回，忽略大小写去重 361 个仓库 | 前 26 轮 3,335 个中有 48 个重复，本轮增加 313 个，全库为 3,648 个候选。 |
| [GitHub 源码树](spislave-trees.json) | 3 个通过 git ls-tree 读取，32 个用 GitHub API。克隆未成时改用 API，同库仅算一次 | 检查 35 棵树。19 棵进入快照，7 棵含无关资源或超出范围，7 棵没有识别到根目录许可，2 棵没有识别到测试入口。 |
| [GitHub 存档](spislave-snapshots.json) | 19 个 ZIP，清单共 396 个文件，逐库记录 commit 与 SHA-256 | 初筛标签 Apache-2.0 共 12，MIT 共 6，未确定 1。文件数是归档清单大小，不能当作逐行读过的文件数。 |
| GitLab | 16 个成功响应的查询返回 8 条，去重 6 个，均读取提交与目录树 | 其中 1 个仅检查前 100 项。有许可记录的 ric96/7seg-4_verilog 只有 RTL、约束、许可和 Makefile，没发现自检台。其余未据元数据确认许可。 |
| Gitee 与未成功请求 | Gitee 8 次成功响应均为空。GitLab 另有 1 次、Codeberg 2 次 HTTP 429，单列 unavailable | 不把限流等同于没有相关项目，也不据此增加 GitHub 候选数。 |

树筛选使用文件名与常见目录启发式。归档只提取满足路径、大小和类型限制的文本用于初筛。进入深审后按提交号重新取得固定快照，核对解包后的文件内容。未执行的候选不记失败。

## 为什么没有直接采用显示项目

- [paulkia/2-counters-seven-segment-display-fsm](https://github.com/paulkia/2-counters-seven-segment-display-fsm) 的 sim/tb_top.sv 内容被注释，缺少可直接执行的自检。
- [GustavsSinats/tt-seven-segment-decoder](https://github.com/GustavsSinats/tt-seven-segment-decoder) 与 [mihail-ivan-ov/tt-priority-encoded-fault-code-display](https://github.com/mihail-ivan-ov/tt-priority-encoded-fault-code-display) 在 test/test.py 检查输出是否可解析，缺少逐个数字对照实际段码的断言。即使输出完全固定，也可能得到可解析的值。
- [mattvenn/seven_segment_seconds](https://github.com/mattvenn/seven_segment_seconds) 的 src/test.py 有计数检查，依赖旧式 cocotb.fork 和赋值接口，未在本轮建立全套验证。保留待筛。
- [adankvitschal/tt-spi](https://github.com/adankvitschal/tt-spi) 的 test/test.py 仍采用 20、30 和输出 50 的模板示例，不能验证一次 SPI 传输。[Materloon/spi_slave_reg16b](https://github.com/Materloon/spi_slave_reg16b) 的文档聚焦 16 位常量返回。若持续选中，DONE 可直接回 ARMED，连续帧边界还需独立核对。本轮没有将额外的连续帧要求认定为该设计的错误。
- [Kouskous56/ttsky-7seg-counter](https://github.com/Kouskous56/ttsky-7seg-counter/tree/7572e2a10ebea0da58ede673c64cee3ec6c97181) 有完整自检和刻意保留的负控。发现一条断言永远触发不了，并在本地工具配置下发现一处漏检。见下文的可重复实验。

## 一份值得保留的退出码对照

[固定清单](spislave-screen/seg7.json)锁定 34 个文件及 Apache-2.0 许可。按照 test.yaml 的 RTL 测试顺序，在 Ubuntu 20.04 上用 Python 3.11.13、Icarus 12.0、cocotb 2.0.1、pytest 8.4.2，固定种子 27。测试目录里依次运行 `make clean`、`make` 和 `! grep failure results.xml`。8 个测试全部通过，0 个跳过，仿真报告墙钟 298.62 秒。见[原始运行](spislave-screen/seg7-ci.log)和 [XML](spislave-screen/seg7-ci.xml)。没有执行仓库上云发布、制版或外部网表流程。

[上游预期](https://github.com/Kouskous56/ttsky-7seg-counter/blob/7572e2a10ebea0da58ede673c64cee3ec6c97181/formal/README.md)与本机五个原始任务逐一相符。本地使用 SBY v0.52、Yosys 0.52、Bitwuzla 0.11.1。作者记录的 Yosys/SBY 为更新版本。旧版 smtio 的命令行参数与新版 Bitwuzla 不匹配，最初出现 BrokenPipeError 并以 16 退出。保留 [0.11.1](spislave-screen/legacy-cli-011.log) 与 [0.8.2](spislave-screen/legacy-cli-082.log) 诊断。最终使用本地包装器将 `--smt2 -i` 转为 `--lang smt2`，仅调整求解器启动方式。没有改动前五项的目标、RTL、属性或假设。这些结果仅说明本机所列工具链的行为。

| 原始任务 | 实测与退出码 | 判断 |
|---|---|---|
| [reset](spislave-screen/seg7_reset.log) | PASS 0 | 约束复位开局，归纳成功。 |
| [free](spislave-screen/seg7_free.log) | PASS 0 | 放开初始状态，归纳成功。 |
| [decode](spislave-screen/seg7_decode.log) | PASS 0 | BMC 深度 1，仅检查 step 0。 |
| [eq_reset](spislave-screen/seg7_eq_reset.log) | UNKNOWN 4 | 作者把修复前的比较器作为负控。归纳未闭合，不能从此断定复位后有可达反例。 |
| [eq_free](spislave-screen/seg7_eq_free.log) | FAIL 2 | 同一旧版，在自由初始条件下给出反例。 |

## 两个独立复核问题

1. [seg7_props.svh 第 224 行](https://github.com/Kouskous56/ttsky-7seg-counter/blob/7572e2a10ebea0da58ede673c64cee3ec6c97181/formal/seg7_props.svh#L224) 的 P7 门控为 `f_out_of_reset && rst_n && !f_rst_n_d`。其中两个历史标志起始同为 0，之后都在同一上升沿采样 rst_n，因此总相等。追加[条件永假断言](spislave-screen/seg7_guard.log)后，归纳证明通过。再用单独副本覆盖 `f_seen_reset && rst_n && !f_rst_n_d`，能在 [step 2](spislave-screen/seg7_witness.log) 到达释放时刻。原门控阻止了 P7 检查。这里没有证明原 RTL 复位有错。
2. 只把数字 0 的一根段线从 `7'b011_1111` 改成 `7'b011_1110`，本地原深度 1 [仍通过](spislave-screen/seg7_broken_decode.log)。在临时副本把深度增加到 2，[原始译码仍通过](spislave-screen/seg7_decode2.log)，[同一注错版在 step 1、属性第 220 行失败](spislave-screen/seg7_broken_decode2.log)。因此本验证环境无法根据原深度 1 的绿灯认定捕获了这个错误。此结论没有外推到作者其他工具版本。

这两项与作者的预期负控分开处理。此版本因验证缺口退出，建议先复核属性是否真正被触发，再比较工具版本和 BMC 深度。

### 复验筛选结论

在平台根目录运行离线核对。只读本目录的日志、XML 与摘要。

```text
python -B research/round27/spislave-screen/proof.py
```

可选的二次实验会重跑五个原始形式任务和五个独立复核任务。按 [MESI 工具说明](../../labs/mesi/README.md)准备同版本私有缓存。另取 [计数器 ZIP](https://codeload.github.com/Kouskous56/ttsky-7seg-counter/zip/7572e2a10ebea0da58ede673c64cee3ec6c97181) 和 [Bitwuzla 0.11.1 Linux x86_64 包](https://github.com/bitwuzla/bitwuzla/releases/download/0.11.1/Bitwuzla-Linux-x86_64-static.zip)，分别存为 `/tmp/seg7.zip` 和 `/tmp/bitwuzla.zip` 或替换为自己的路径。脚本执行前验证版本、两个 ZIP 的 SHA-256、上游文件清单和平台 runtime.py，所有任务使用独立 /tmp 副本，用毕清理。未分发第三方二进制文件。

```text
wsl.exe -d Ubuntu-20.04 -e /usr/bin/python3 -B -s research/round27/spislave-screen/proof.py --rerun /tmp/seg7.zip /tmp/bitwuzla.zip
```

[交付脚本二次验收](spislave-proof-rerun.log)已重复获得同样的 10 个状态。脚本打印首组归档状态后才启动实际任务。退出 0 表示复现筛选结论，并未授予项目准入。

## 入选的 SPI 从机

[固定版 MIT 工程](https://github.com/XhovaniM8/spi-register-slave/tree/3f3cad908f17d679aca7bd360ec0430fa99fe560)保留全部 10 份文件。该提交没有 GitHub Actions。按上游的 [Makefile](../../labs/spislave/vendor/spislave/Makefile) 检查仿真、静态检查、波形和清理四个目标。另有 [Vivado 原始版构建](spi-impl/)，不与仿真重复计次。原版只计一个自检入口。

平台独立测试台初稿曾在复位后的第一次读出现 [LED control](spislave-screen/scoreboard-reset-order.log)。初稿在每次读回之前只把对应地址的参考值清零，读状态地址 02 时控制地址 03 还保留旧值。硬件在同一复位沿清除所有可写地址。修正独立模型的清零顺序后，原 RTL、LED 对照和其他断言全部保留，完成 [7,303 次选中窗口及 845 拍自检](../../labs/spislave/logs/spislave.log)。[提前一位的故障](../../labs/spislave/logs/spislave.fault.log)在第 270 拍检出，随后一拍寄存器变为 52。额外 [GTKWave 验收](../../labs/spislave/logs/wave.log)只打开本轮生成的 VCD。
