# 第 24 轮 · 从单个比特翻转追到一条漏报的状态

北京时间 2026 年 12 月 30 日。先查 SPI Flash 控制器，再看串行帧的检错与存储器的单错纠正、双错检出。优先保留能从外部读口建立独立判据、允许直接检查状态字段的项目。本轮只新增一项独立上游工程。

## 实际检索范围

- [GitHub 检索词和结果](secded-search.json) 保留连接器返回的 39 组查询，每组第一页至多 30 项。累计 265 个仓库名称，本轮按 owner/repo 忽略大小写去重为 245 个。只按名称统计，没有把不同名称视为不同底层设计的证明。
- [目录记录](secded-trees.json) 含 49 棵带提交号的目录树。14 棵取自 GitHub 树接口，35 棵来自只取提交和目录的 Git 命令。树接口有 11 次 HTTP 403 限流，随后均取到对应目录，同仓库只计一次。按路径预筛，19 个因包含素材、输出物或超出本轮范围而未取归档，18 个未匹配根目录的常见许可文件名，1 个未匹配测试或构建入口，余下 11 个进入 ZIP 初筛。根许可未匹配时，本轮不假定它可再分发，也不据此断言作者没有声明许可。
- [跨平台和归档记录](secded-snapshots.json) 逐个列出 11 份 GitHub 默认分支 ZIP 的包摘要和完整提交，合计 288 个非目录文件项。单包限制 10,000,000 字节。初筛只抽读符合后缀、安全路径、非链接和单文件不超过 250,000 字节条件的代码或文本，统计不等同于阅读每个文件。根许可关键词初筛命中 6 份 MIT、4 份 Apache-2.0、1 份未识别。需另核查各依赖自己的声明。
- GitLab 13 组成功查询，每组上限 50，累计 6 个名称，去重后 5 个。抽查的 [_michal_/crc16_vhdl_verilog](https://gitlab.com/_michal_/crc16_vhdl_verilog/-/tree/ccaa1302cd38680f459561f9ca566da604622822)、[giulsiano/DSD-CRC-VHDL](https://gitlab.com/giulsiano/DSD-CRC-VHDL/-/tree/84d69cc4ea93cffabcb945d17822e8a2dd497fc4) 和 [mustafasultan/qspi-flash-controller](https://gitlab.com/mustafasultan/qspi-flash-controller/-/tree/3c780ff4eb57352bcf90914afd23341eef25ae38) 的项目许可字段为空，分别取到 8、68、5 个目录项，未进入准入。Gitee 2 组查询均返回空列表。Codeberg 查询返回 HTTP 429，单列失败。

## 候选取舍

以下均为静态筛选，未记作仿真失败。

- [shalan/MS_QSPI_XIP_CACHE](https://github.com/shalan/MS_QSPI_XIP_CACHE/blob/c45f6278daa07c4aa36e8683e2650d4aa851863b/verify/vip/sst26wf080b.v#L1) 的根许可证是 Apache-2.0，但随附的 Flash 模型文件头单独声明专有权利。本轮无法确认整套依赖的再分发许可。[shalan/QSPI_XIP_CTRL_DMC](https://github.com/shalan/QSPI_XIP_CTRL_DMC/blob/0f210dd155731e8ea26b2f64482617f50bf5adf6/dv/QSPI_XIP_CTRL_DMC_TB.v) 的读任务发出总线请求，未看到对每次读取的独立期望比较。
- [ultraembedded/core_spiflash](https://github.com/ultraembedded/core_spiflash/tree/5c9575ab2820fea64ad5307bfa736fe94ca87881) 的目录未匹配测试入口。[AccurateRTL/lio_qspi_axil](https://github.com/AccurateRTL/lio_qspi_axil/tree/f8c5c91d0663648611d9c45d4279971e9cf619ec) 包含 cocotb 包装层，当前 13 个文件中未找到配套 Python 测试。
- [Finnetrib/axis_crc_checker](https://github.com/Finnetrib/axis_crc_checker/blob/b5ffd72e4248e8cb323cfad57171dbc52fcbf677/questa/test_chisel/qrun.f#L5) 的一条回归路径依赖目录外生成的 Chisel 文件，当前快照不能单独覆盖全部入口。[ayoub-ac/crc-fpga-core](https://github.com/ayoub-ac/crc-fpga-core/blob/5d491c50cf756a7c5f84f906237e6374f34f4c2d/LICENSE.md) 的自定义许可说明经核查列出 GPL-3.0-or-later 或商业许可，README 也标注实验性和待独立核验，暂不计作已验证项目。
- [bard0-design/crcZero](https://github.com/bard0-design/crcZero/blob/98c55152fa9724990eac47aa8a0107557c7396ef/.github/workflows/ci.yml) 有独立的校验生成器、Icarus 和 GHDL 仿真、跨语言及多工具综合检查。本轮未完成其全部工作流，列为后续候选。
- [RVCE-ECE/tt_secded_ecc](https://github.com/RVCE-ECE/tt_secded_ecc/blob/0084e5ed0fc90d7c01540b1201259c1901a7d58d/test/test.py) 和 [DhruvTathicherla/tt_secded_ecc](https://github.com/DhruvTathicherla/tt_secded_ecc/blob/2a3675895ac759e83e4b16d8b0ed25e67bbf49ea/test/test.py) 的 8 位编解码器测试文件字节相同，摘要均以 `a5a6fc6c` 开头。它们可用于后续研究数据空间的穷举。本次选了额外提供寻址、连续读和复位行为的存储器。

## 准入材料

[vrctsssundaram/32-bit-secded-memory](https://github.com/vrctsssundaram/32-bit-secded-memory/tree/50b25152d3637c457724ac10c448110c8304478a) · [MIT 原件](../../labs/secded/vendor/secded/LICENSE) · [固定提交和全部文件摘要](../../labs/secded/source.json) · [复现说明](../../labs/secded/README.md)

默认分支 ZIP 的 SHA-256 以 `4b1280e0` 开头，指定提交 ZIP 的 SHA-256 以 `cfba505b` 开头。外层目录不同，解包后 12 个原始文件的相对路径和逐字节内容相同。保留两份上游 CI 配置。上游 docs/RESULTS.md 引用历史提交，此次独立执行使用 `50b25152d3637c457724ac10c448110c8304478a`。

1. [正常记录](../../labs/secded/logs/secded.log) 在隔离的 WSL 临时目录执行原始 `make test`。Icarus 12.0 的五组检查分别为干净字、数据单错、数据双错、分组校验位单错和总校验位单错。原测试台在 280 ns 结束，平台计 1 项通过。保留 RTL 无显式时间单位的提示，核对模块内无延时，三个测试台均指定 1 ns / 1 ps。
2. [综合原文](../../labs/secded/logs/synthesis.log) 来自上游另一目标 `make synth`。固定 Yosys 0.52、注错参数默认关闭。两次 CHECK 零问题，共 3,537 个通用单元。报告明确说明 memory 展开为寄存器，可查到 624 个存储用使能触发器。没有据此承诺 SRAM 硬宏、上板或静态时序结果。
3. [独立扫描](../../labs/secded/sweep.sv) 为 16 个地址各选一个确定的字，逐个检查干净状态、39 种单错和 741 种双错。共 12,496 行[实测记录](../../labs/secded/logs/sweep.log)，包括 16 个干净字、624 个单错和 11,856 个双错。第二个实例关闭注错，逐行作对照。最后写满再倒序读取 16 个位置。SV 依据已知翻转事件独立检查输出，另用 [Python 位置表](../../labs/secded/model.py) 复算码字、综合征和奇偶。未穷举所有数据内容，未覆盖三位及以上翻转，遵循上游同址操作串行化的约定。
4. [负控记录](../../labs/secded/logs/secded.fault.log) 仅在临时副本修改第 75 行，遗漏总校验位单错时的纠正标志。上游第五组读回在 276 ns 报错。独立短测第 12 拍注入，第 13 拍在 146 ns 读回正确数据但状态错误，立即停止。正常 20 拍、负例 14 拍。两场仿真各自计时。
5. [独立浏览器检查](../../tests/secded_ui.py) 遍历所有 12,496 项界面选择，逐项比对原始记录和页面推导的综合征，另查 34 个短测时刻、四种视口、两课书签和 12 组证据破坏。运行 [secded-gate.py](secded-gate.py) 可绕开外层档案摘要直接测试内部判据，其中故意改动延迟、状态、掩码和综合报告的 [25 组反例](secded-gate.log) 全部被拒绝。
