# 第 26 轮补充审查 · 数字按键与帧编码

本轮只把 [NEC 发送器](../../labs/nec/README.md) 加入实战。所有筛选与仿真均在本地进行。CAN 仅检查独立数字逻辑是否有完整的功能自检。下面的检索量包含重名、历史项目、无关匹配和镜像。

## 样本怎样计数

- [GitHub 原始词与返回名称](nec-search.json) 使用连接器，每词取第 1 页，最多 30 个名称。86 个查询、356 条匹配，按所有者和仓库名忽略大小写后共 319 个。按 [历史去重脚本](../count.py) 的顺序，I²S 之后已有 3,074 个，本批再新增 261 个，58 个已见，累计 3,335 个。统计只表示检索覆盖面。
- [85 个 GitHub 文件树](nec-trees.json) 为 git 浅层裸仓的 HEAD，使用 `git ls-tree -r HEAD` 记录提交、文件路径线索。按先后互斥归类，14 个因含素材、额外文档或不符范围而暂略，48 个没有识别到根许可证文件名，6 个没有识别到测试路径，17 个进入 ZIP 静态检查。文件名规则会漏掉其他布局，不能据此断言上游无许可或没有测试。
- [快照与跨平台清单](nec-snapshots.json) 收录 17 个 ZIP 的提交、摘要和 489 个文件条目计数。初筛根目录许可标签为 Apache-2.0 9 个、MIT 7 个、未被自动规则识别 1 个。同一提交的镜像仍可能有不同仓库名，文件数也包含镜像，不能视为不同的工程。
- GitLab 20 个成功查询，101 条匹配，按名称忽略大小写后 77 个。检查 6 份项目元数据与目录树。PositiverHeld/mac-plus-ps2 标注 Apache-2.0，但核心是微控制器程序。其余五份未取得明确的许可字段。其中 OMGhozlan/CanVHDL 达到 100 项分页上限。Gitee 的 5 个查询均返回空数组。GitLab 另 1 次和 Codeberg 2 次返回 HTTP 429，单独记录。不同平台的数字未相加。
- 这一批有 3 个 GitHub 仓库进入实际仿真。两个 PS/2 项目被排除，1 个 NEC 项目通过本轮 RTL 门槛。四项测试、两种额外导出和独立探针按不同口径列示，详见下文。

## 实际运行后排除

[kitune-san/KFPS2IRKB，MIT](https://github.com/kitune-san/KFPS2IRKB/tree/5812164f5eb1112488ab4d4632fdec78f176af56) 之前曾因 Icarus 12 的任务内 return 限制而退选。本轮重新在私有目录使用 [Icarus 13.0](https://conda.anaconda.org/conda-forge/linux-64/iverilog-13_0-ha738cfc_0.conda)，包 SHA-256 为 `7d9dd908a6b621f0358da8f651b8a81a2c9fa877d1263c23f32b7005a180038e`。未经修改的 `TESTBENCH/Test_KFPS2KB.sh` 和 `Test_KFPS2IRKB.sh` 都能展开。前者等待中断断言超时，后者等待发送开始超时，均退出 1。[原版两次输出](nec-screen/ps2.log) 保留。部分刺激正好和上升沿重合，有竞态风险。仅凭这些输出不能断定错误属于 RTL 或测试台。

[benpayne/tt08-ps2-68k，Apache-2.0](https://github.com/benpayne/tt08-ps2-68k/tree/a1691c78f5e5c58e79b57d67b1867b62f78c7867) 的原版 CI 流程采用 Icarus 12.0、Python 3.11.13、cocotb 1.8.1、pytest 8.1.1。[五个原测试均通过](nec-screen/ps2tt-ci.log)。[说明](https://github.com/benpayne/tt08-ps2-68k/blob/a1691c78f5e5c58e79b57d67b1867b62f78c7867/docs/info.md) 的判帧阈值为高电平超过 10 kHz 半周期，即 50 µs。[源码](https://github.com/benpayne/tt08-ps2-68k/blob/a1691c78f5e5c58e79b57d67b1867b62f78c7867/src/ps2_decoder.v) 实际计满 2,500 个 25 MHz 周期，外部还有去抖。

[额外引脚探针](nec-screen/ps2_gap.sv) 向原版顶层输入 F0、15 两帧，各自从空状态开始测试两种间隔。测量前一帧停止位的时钟上升到下一起始位时钟下降之间的总高电平。150 µs 时有两次 valid，75 µs 时仅一次。有效输出在最近停止位的时钟上升后约 105.28 µs 出现。[输出记录](nec-screen/ps2-gap.log) 可以重查。此处检验的是工程自己声明的行为，未推断其他 PS/2 实现或整套规范。复核时将探针复制到对应提交根目录，执行以下命令。

```sh
iverilog -g2012 -s gap -o gap.vvp src/*.v ps2_gap.sv
vvp gap.vvp
```

## 为什么选 NEC

[matthewpoh-ops/ttgf-ir-remote](https://github.com/matthewpoh-ops/ttgf-ir-remote/tree/3d07f7c786021c629152b09ce5c33f3676368fc2) 以 22 个原文件、[Apache-2.0 许可](../../labs/nec/vendor/nec/LICENSE) 和 [逐文件哈希](../../labs/nec/source.json) 锁定。对比固定提交与 HEAD 压缩包解出的每一份文件，内容完全一致。原代码把接收按键、发送快照、时序计数器、取反和独立载波分开。可从一段包络跟到一个字节，再检查整个帧。上游用接收端视角量 67 段时长，适合讲解驱动和监视分工。

1. [CI 仿真](../../labs/nec/logs/nec.log) 四项全部通过，[XML](../../labs/nec/logs/ci.xml) 明确记录每个测试名和时长。原生 `make -B` 强制重建与上游指示的文件名调整后 VCD 导出也复跑通过同一组四项，见 [格式运行记录](../../labs/nec/logs/formats.log)。这些复跑没有重复计入用例数。
2. 平台另外提供 [无层级窥探的测试台](../../labs/nec/timeline.sv) 与 [参考模型](../../labs/nec/model.py)。外部时钟 2 MHz，按键高四拍并保持数据。逐拍检查两次完整发送、最后一个忙沿、地址切换、载波、第三次发送复位等 432,054 个采样点。只有输出边沿和教学采样点进入 TRACE。
3. [同长故障副本](../../labs/nec/logs/nec.fault.log) 保持命令反码正常，仅让地址原样重复。两个选定地址都是四个 1，两帧 BUSY 仍各 108 ms。第 56,250 拍第一次偏离，共 18,000 个采样点不一致。仿真记录至结尾才以 1 退出。
4. 上游 test.yaml 与文档支持的自带 RTL 目标全部实跑。门级测试需要另行制版产生的网表、外部 GF180MCU 模型。未做门级、FPGA、物理红外、异步亚稳态或所有 65,536 种地址与命令的穷举。输入保证按键同步时数据保持稳定。

## 其余静态评审线索

- [dpiegdon/verilog-can](https://github.com/dpiegdon/verilog-can) 根 LICENSE 有 GNU LGPL 说明，初筛工具未自动识别。README 明示尚未实现可工作版本。[afifmoh6923/can-asic](https://github.com/afifmoh6923/can-asic) 的默认 src 是待学生完成的骨架，仅运行另附参考实现不能代表默认目标通过。
- [andrekandore 的 CAN 控制器](https://github.com/andrekandore/ttihp25b--tt_um_andrekandore_CAN_CTRL)、[bristol-silicon/periph-rotary](https://github.com/bristol-silicon/periph-rotary)、[dg3vw/tt_rotary_encoder](https://github.com/dg3vw/tt_rotary_encoder) 仍在检查示例的 20 加 30。另一个名称多出前导连字符的 CAN 模板未发现相应功能自检。Willmac16/fpga-can 有驱动时序，未找到独立合格判据。
- [depaya2000 的 PS/2 工程](https://github.com/depaya2000/PS2-Keyboard-Interface-FPGA) 需要其指定的 Quartus II 和 Questa SIM 环境。没有用其他工具替代后声称跑通。[benpayne/tt07_ps2_decoder](https://github.com/benpayne/tt07_ps2_decoder) 静态检查 valid 仅据奇偶位和数据位，不核对完整起止位。[spark2k06/KFPS2IRKB](https://github.com/spark2k06/KFPS2IRKB) 超时时也可正常结束，缺少可依赖的逐项结果。
- allenblade-commits 的十六进制矩阵键盘测试台循环按键但不自动比对结果。faramire 与 OpenMicrochips 的同一旋钮提交使用无条件通过的断言。另一个 [正交编码器项目](https://github.com/swaathir0105/quadrature-encoder-fpga/tree/32b0827f81817f3bf17b70298458707ec8e1c7cd) 有五套仿真入口，但说明明确指出当前使用内部模拟器，原 AXI 检查仍驱动外部输入，计数与故障检查会失败。本轮没有替换顶层或把静态说明当作实测。
