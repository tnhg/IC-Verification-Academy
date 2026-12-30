# 第 23 轮 · 从 VGA 引脚追到画面撕裂

北京时间 2026 年 12 月 30 日。本轮检索 VGA 与视频时序、I²S 数字接口、CAN 控制器。保留可复现的上游自检和额外的独立检查。只有通过准入的 VGA 工程进入运行库。

## 读懂检索数据

- [GitHub 查询](vga-search.json) 来自仓库连接器。46 组查询各最多取 30 项，累计 404 个名称。按 owner/repo 忽略大小写去重为 352 个。分叉名称不同仍分别记录。例如两棵 liteCAN 仓库的提交恰好相同。本轮数据未跨轮去重。
- [目录初筛](vga-trees.json) 有 43 棵带提交的树。23 个进入归档筛查，13 个未匹配到根目录常见许可文件名，4 个未匹配到测试或构建路径，2 个按素材过滤规则跳过，1 个按体量暂缓。规则只用于筛选。例如有些项目可能将许可写在源文件头。带有素材目录或媒体文件的两个仓库仅查看目录，未下载其归档。
- [快照和跨平台清单](vga-snapshots.json) 记录 23 份 GitHub 默认分支 ZIP 的提交及 SHA-256，共有 597 个非目录项。ZIP 单包上限 10,000,000 字节。初筛只取路径安全、非链接、扩展名符合源码或纯文本筛选条件且不超过 250,000 字节的文件。根许可关键词命中 17 份 MIT、5 份 Apache-2.0，另 1 份未识别。手工查阅后者即 [WangXuan95/FPGA-CAN](https://github.com/WangXuan95/FPGA-CAN/blob/49e4413d2cd74747e42d00c2f079e4d8253147b3/LICENSE)，正文为 GPL 第 3 版。上述计数仅代表检索和静态检查，未将全部候选计入实跑数。
- GitLab 成功返回 11 组，每组最多取 50 项，累计 78 个名称，去重为 75 个。[mmunir24/qSVS](https://gitlab.com/mmunir24/qSVS/-/tree/03500d64c891bc5de243270228fc954d097a83c4) 给出 BSD-2-Clause，15 个目录项主要为 AQFP/SFQ 库和 SDF 工具，与本轮接口目标不符。另有 6 次 GitLab 详情请求和 Codeberg 查询返回 HTTP 429，Gitee 返回 HTTP 403。失败请求只记状态。

## 取舍示例

以下均为静态审查结论，不代表运行失败。

- [ayala-stein/i2s_tx_uvm_verification](https://github.com/ayala-stein/i2s_tx_uvm_verification/tree/b6f0474778a69b7911685f14592a572d7f7d167d)、[Sumanthsegu/I2S-Verification-IP](https://github.com/Sumanthsegu/I2S-Verification-IP/tree/0c29c7170334e71c1f04f01a01c93345400ae801) 和 [xshangyong/uvm_cam2vga_tb](https://github.com/xshangyong/uvm_cam2vga_tb/tree/2f2817279ba5b13550ee6dbcdf21e97d87a79b1a) 未匹配根目录 LICENSE、LICENSE.md、LICENSE.txt 或 COPYING，本轮未确认可再分发条款。
- [rrrh/i2s_loopback_tt](https://github.com/rrrh/i2s_loopback_tt/blob/12eea25c5d10e503c375dcab09180723ee93fd58/test/test.py#L37) 与 [BigTurtle8/tt-i2s-transmitter](https://github.com/BigTurtle8/tt-i2s-transmitter/blob/629381410b88ec5f790990f776557e6826453b10/test/test.py#L37) 的 cocotb 测试保留示例断言，判断输出是否为 50，不能据此验收 I²S 串行帧。[diegofa2004/i2s-modules](https://github.com/diegofa2004/i2s-modules/blob/29af695b0c35e9bdaa3405b85f79d697397f6b66/tb/i2s_tb.v#L113) 有四组期望比较，但失败只打印文本。快照没有自带完整运行入口，测试段末尾也没有用失败状态结束仿真。
- [efabless/EF_I2S](https://github.com/efabless/EF_I2S/blob/d335705ff10cbaf1eae6e42da9d41871551c5245/verify/uvm-python/Makefile#L7) 有可继续研究的多总线验证环境。Makefile 依赖 `ip/EF_IP_UTIL/hdl/ef_util_lib.v`，快照的 ip 目录只有忽略文件，README 另列外部安装方法。本轮未锁定这条依赖链，保留后续研究。
- [jbp261/VGA-Timing-Controller](https://github.com/jbp261/VGA-Timing-Controller/blob/12e39114893a1d94e17b855cd514b948a58c7761/testbench.v) 在场同步边沿输出时间后停下，要求人工看波形。[bristol-silicon/periph-video](https://github.com/bristol-silicon/periph-video/blob/0bef59df1d70ae342626a2eb43580cb4f9762649/test/test.py) 的寄存器读回用例不足以确认整帧图像。
- [WangXuan95/FPGA-CAN](https://github.com/WangXuan95/FPGA-CAN/blob/49e4413d2cd74747e42d00c2f079e4d8253147b3/SIM/tb_can_top.v#L18) 有 PHY 模拟和 10 ms 波形输出，当前顶层未看到可用于本轮验收的逐帧独立判据。[Ashna-2021/RV32-CAN-SoC](https://github.com/Ashna-2021/RV32-CAN-SoC/blob/8356200c97940ce6609246211539eb42ae5b09b4/Makefile) 的默认入口集中在 CAN CRC 单元和带固件的 CPU，并未据此确认真实 CAN 帧收发。

## 通过的项目

[zaaynn123/VGA_FPGA](https://github.com/zaaynn123/VGA_FPGA/tree/cdb6c2caa74cc42a7987e1331f463236440bc44c) · [MIT 原件](../../labs/vga/vendor/vga/LICENSE) · [上游 12 个文件逐项摘要](../../labs/vga/source.json) · [复跑方法](../../labs/vga/README.md)

本次将默认分支 ZIP 与指定完整提交的 ZIP 解开逐文件比对，去除不同的外层目录名前缀后，12 个文件逐字节相同。默认分支包摘要以 `0382c719` 开头，固定包以 `7a01839c` 开头。运行库保留固定提交原件及上游说明、约束和 CI 文件。回放不读取上游说明图，画面全部来自本机仿真实测。

1. [上游正常自检](../../labs/vga/logs/vga.log)。核对 Makefile 和模拟流程后执行未改动的 `make test`，按上游 `-g2005` 使用 Icarus Verilog 12.0。只计 1 次通过。测试台核对 2,457,601 个可见样本和 930,400 个消隐样本，输出 8 幅完整 P3 文件。多出的一个可见样本来自开始写出上一帧时已读到下一帧第一个像素。
2. [独立引脚检查](../../labs/vga/probe.v) 用下降沿固定采样，完全独立于内部像素使能和计数器。三帧共比较 1,260,000 个像素时隙，外加 3,780,000 次中间保持。两次开关变化分别在可见区和场同步刚结束后。正常日志摘取 28 个停点。
3. [定向负控](../../labs/vga/logs/vga.fault.log)。只在临时副本移除图案更新的场同步条件。原测试台记录 991,863 处颜色差异，首处换成画面坐标为 (3, 240)。[独立图像模型](../../labs/vga/pixels.py) 对正负两组共 16 幅图核对 4,915,200 个像素。另一场独立探针仿真在 3280 ns 的 (80, 0) 读到 FF，期望 FC，随即停止。该负控仅有 5 个探针停点。
4. [语言模式对照](../../labs/vga/logs/language.log)。未改动原始 Verilog。同一份启动探针在 80 ns 检查首个可见像素。Icarus 12 的 `-g2005` 为 FF，`-g2012` 为 XX，两者在 120 ns 的第二个像素均为 FF。仅上游规定的前者用于准入。启动对照不计正例，也不把单个工具的现象外推到其他模拟器。
5. [离线复核](../../labs/vga/audit.py) 除逐文件摘要外还复算每份日志与 PPM。[破坏测试](vga-gate.py) 直接调用下层内容检查器，在私有副本中改变时刻、计数、颜色、退出码、图片、行索引等，实测 [21 个异常全部被拒绝](vga-gate.log)。[浏览器验收](../../tests/vga_ui.py) 另从原始图像还原 RGB 字节，计算摘要与浏览器完整画布比对，覆盖四个视口、两节课的书签以及 14 组证据缺失、交换或改写。

## 适用范围

使用 100 MHz 理想系统时钟和 25 MHz 像素使能，帧率约为 59.52 Hz。检查数字接口、仿真启动与图案更新时机。未运行板级综合或模拟真实开关抖动、亚稳态、模拟电压及显示器容限。上游测试台先等待同步锁定，独立探针从上电开始补查。浏览器缩略图可能弱化窄线，精确颜色以坐标取值和 PPM 为准。
