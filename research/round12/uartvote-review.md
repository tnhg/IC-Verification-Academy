# UART 接收采样与校验项目复核

北京时间 2026 年 12 月 30 日。站内已有 UART 正常收发和 SPI、I²C 示例，本轮聚焦异步输入同步、采样分歧、成帧时机和一个字的接收缓冲。

## 发现与静态审查

- [GitHub 连接器查询](uartvote-search.json) 包含 27 个检索式，涉及 PS/2、UART 奇偶校验与过采样、串并转换、曼彻斯特编码、脉冲译码等方向。每次至多取 30 项，共 74 条命中，按 owner/repo 忽略大小写去重后 57 个名称。
- [候选快照](uartvote-snapshots.json) 保留 43 份 GitHub 默认分支 ZIP 的提交号、文件数、归档摘要和许可线索。这 43 份根目录中均识别出 MIT 字样，只有入选工程完成许可全文复核、固定版二次取源及仿真。静态初筛主要检查 HDL、验证台、自检和运行入口线索。初次解读一份 ZIP 时遇到 Windows 不支持的带末尾空格目录，之后跳过不兼容路径，仍保留其归档元数据。
- GitLab 项目 API 查询 12 次，得到 12 个去重后的名称，另查 6 份许可元数据、提交号和文件树。项目查询至多返回 50 条，文件树仅取首 100 条。两份达到这个上限的文件树在记录中已标注。Gitee 5 次请求返回空数组。Codeberg 请求返回 HTTP 429，未作为空命中统计。

## 唯一入选项目

[Aleksandar1567/uart-receiver-verilog](https://github.com/Aleksandar1567/uart-receiver-verilog/tree/991fd7c52769dd830b940211674890d0226aca8c) 采用 [MIT 许可](../../labs/uartvote/vendor/uartvote/LICENSE)。按提交号重新下载，确认与初筛归档的内部路径和 19 份文件内容完全相同。两份 ZIP 的顶层目录名不同，固定版摘要见 [source.json](../../labs/uartvote/source.json)。

1. 审查 [UART RTL](../../labs/uartvote/vendor/uartvote/rtl/uart_rx.v)、[分频器](../../labs/uartvote/vendor/uartvote/rtl/baud_gen.v)、[记分板和测试台](../../labs/uartvote/vendor/uartvote/tb/tb_uart_rx.v)、[波形测试](../../labs/uartvote/vendor/uartvote/tb/tb_wave.v)、[SVG 生成器](../../labs/uartvote/vendor/uartvote/scripts/wave_svg.py)、[Makefile](../../labs/uartvote/vendor/uartvote/Makefile) 和 [CI 文件](../../labs/uartvote/vendor/uartvote/.github/workflows/ci.yml)。确认测试使用原始引脚、独立期望队列和错误标志核对。上游 T9 的扰动时刻依赖内部信号，平台新增测试改为从复位释放时刻独立安排全部原始输入。
2. 原版 `make lint` 通过三个参数配置。`make test` 完成上游五种配置的回归，记分板核对 1,238 个接收字、1,313 次检查，错误 0。两种无校验配置按原设计跳过 T5。原脚本只显示摘要，本地保留每个 vvp 的完整子日志、结束时刻和退出码。初次试做额外子日志抓取的临时脚本遗漏了初始化，在仿真前失败。补齐本地脚本后重新复跑，不改变上游记录和判据。
3. 原版波形测试完成，脚本从 VCD 重画两份 SVG。ZIP 不含 Git 历史，因此将原 CI 的 Git 差异检查替换为与上游归档的 SHA-256 核对。测试前移除临时副本里的两份 SVG，确保验证的是再生成文件。未执行独立于 CI 的开发板估算、网表制图或综合。
4. [奇偶校验交叉](../../labs/uartvote/formats.sv) 对全部字节、两种线上校验位和两种停止位取笛卡尔积。两个独立配置的接收器共观察 2,048 次结果。[读取时机](../../labs/uartvote/host.sv) 在第二帧完成前、同时、之后及未读取的四种情况下核对旧字保持、过载和新字错误标志。
5. [三点样本组合](../../labs/uartvote/samples.sv) 以 8 倍、16 倍过采样解读两个字节，在十个符号位置上各测试八组三点输入，记录共 [320 行](../../labs/uartvote/logs/samples.txt)。独立 [Python 模型](../../labs/uartvote/checks.py) 取中值重建接收数据、噪声、校验和停止位错误，逐行核对一致。
6. [定向探针](../../labs/uartvote/timeline.sv) 发送 8E1 字节 96。D3 中的单周期脉冲经两级同步使三个样本为 010。独立负例只在临时 RTL 把多数投票改为单取中间样本。对照 [原版第 225 行](../../labs/uartvote/logs/uartvote.log#L225) 与 [故障版第 35 行](../../labs/uartvote/logs/uartvote.fault.log#L35)，cycle=296 首次出现被采纳的判决差异。cycle=680 发布结果时原版为 96，注错版为 9E 且校验报警，故障探针报 WORD_MISMATCH，vvp 退出 1。
7. 在 Windows 和 WSL 上离线审核均通过。额外 20 份故意损坏的日志和 3 份错误样本表均未通过语义核对。独立交互页在 1440、768、390、320 像素宽下核对两份实测记录全部 11 个符号，逐行切换 320 组三点样本，拒绝 34 组缺失、颠倒和篡改的输入。

合计 9 组正例，包含 5 种上游配置和 4 项独立检查。仅覆盖测试所列的数字时序、数据与故障组合。无法据此估计亚稳态概率、模拟电气抗扰性或任意频率下的行为。

## 其他候选处置

| 候选 | 静态判断 |
| --- | --- |
| [kitune-san/KFPS2IRKB](https://github.com/kitune-san/KFPS2IRKB) | 有 Icarus 脚本和自检。对象为 PS/2 键盘到 PCjr 的转换，后续适合做按键码与串行帧专题 |
| [AlnetharyT/ps2-interface](https://github.com/AlnetharyT/ps2-interface) | cocotb 分层测试，仓库指定 Intel Questa，说明文档标注仍在开发 |
| [Muhad33/verilog-uart](https://github.com/Muhad33/verilog-uart)、[Sashinth16/UART-Transceiver](https://github.com/Sashinth16/UART-Transceiver) | 均有自检，包含发送端和回环方向。现有站内 UART 已涉及相关功能，本次优先选择能系统演示同步采样和校验的接收器 |
| [vishrutsharma777/manchester-encoding](https://github.com/vishrutsharma777/manchester-encoding) | 有链路注错与多模型检查入口，可供后续曼彻斯特编码训练复核 |
| [smartfoxdata/ps2_ascii](https://github.com/smartfoxdata/ps2_ascii)、[porzell/PS2_Keyboard](https://github.com/porzell/PS2_Keyboard) | 初筛未找到配套的独立自检流程 |
| [Sn9490/UART-with-Fifo-Rtl-Design-](https://github.com/Sn9490/UART-with-Fifo-Rtl-Design-) | 初次解读 ZIP 发现带尾部空格的上游目录，Windows 直接解包兼容性不足，未作为可移植工程 |
| [32954/uart](https://gitlab.com/32954/uart) | BSD-2-Clause，VHDL 和 Python 运行入口，可用于拓展不同语言工具链 |
| [hanane-group1315252/uart-verification](https://gitlab.com/hanane-group1315252/uart-verification)、[ana-pgodoy/uart-verification](https://gitlab.com/ana-pgodoy/uart-verification)、[amirrassafi/PS2-keyboard-vhdl](https://gitlab.com/amirrassafi/PS2-keyboard-vhdl) | 文件树含测试材料，查询未取得可信许可依据，暂不分发 |

除选中工程外，其他项目均未运行，不判定其仿真成败。
