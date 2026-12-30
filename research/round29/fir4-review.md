# 四抽头 FIR 项目筛选与独立验收

2026-12-30。重点检索定点滤波、直方图、数据采集与 SDRAM 控制器。先从名称去重，再按目录里的许可、RTL、文档、自检和工具依赖确定复核范围。本轮只用数字测试序列，不引入音频、图像等测试素材。

| GitHub 检索口径 | 数量 |
| --- | ---: |
| [连接器原词、顺序、名称和 ID](fir4-search.json)，每组取第 1 页，最多 100 条 | 32 组 |
| 返回次数 | 522 |
| 以 owner/repo 转小写、按仓库 ID 分别去重 | 各 500 |
| 第 28 轮结束时的 GitHub 并集 | 4,092 |
| 与历史重叠 | 22 |
| 新增检索名 | 478 |
| 累计不同检索名 | 4,570 |
| [新增中取得固定提交、完整递归目录](fir4-trees.json) | 21 |
| [进一步下载归档并核对文件](fir4-snapshots.json) | 5 |
| 在本机尝试原生仿真 | 2 |
| 通过全部数字自检，仍待板级检查 | 1 |
| 本轮正式入库 | 0 |

这 21 个递归目录均无截断，提交及根树各有 21 个不同 SHA。10 个目录根部未找到 LICENSE 或 COPYING，未据此排除其他位置可能存在授权。HDL 数按扩展名统计，test_paths 按文件路径、脚本和工作流关键词筛选，不能代替代码审查。举例说，Alifizz01 的抽取滤波器和 metehankocaman 的移动平均项目都能找到测试路径，但未确认许可。yifeng-ethz 的直方图项目验证范围大，保留目录线索，未执行。

另有 20 个 GitHub 请求返回 403，一项传输中止。连接器为其中 19 个仓库核实了提交，缺少完整树，不能算作完整审查。GitLab 的 11 次公开查询、Gitee 的 5 次查询各取首 50 条，一共得到 1 个 GitLab 名称。JelenaBanjac/AverageBlock 的项目 API 未返回许可证，递归树仅取首 100 项，未确认分发许可。Codeberg 第一个请求即返回 429，未计成功。上述结果保存在 [快照与跨平台记录](fir4-snapshots.json)，不加入 GitHub 去重统计。

## 五份归档的去留

固定提交后核对仓库 ID、非 fork 标记、许可、归档与递归树的文件清单、每份文件的字节长度和 Git blob 编号。

* [Albin-cleatus/fixed-point-fir-rtl](https://github.com/Albin-cleatus/fixed-point-fir-rtl/tree/fd5a9d164efe89226ded684aa08eb67d785291bf) 暂缓收录。MIT 原件 64 份，根树 a72a0613e38af84856c07bf37cda28dbae57d061。上游有三种算法实现、两份 Makefile、三份 CI、形式性质、板级包装的数字自检和带负控的文件流测试。[作者说明](https://github.com/Albin-cleatus/fixed-point-fir-rtl/blob/fd5a9d164efe89226ded684aa08eb67d785291bf/NOTICE.md) 披露 AI 辅助开发。
* [Kartik-1108 的参数化 FIR](https://github.com/Kartik-1108/Parameterized-Pipelined-FIR-DSP-Accelerator/tree/ff3bdc448c03eea8dd60e3ed2d209de3ee05995e) 在独立临时目录用原脚本 `bash sim/run_sim.sh` 跑默认配置。8 抽头、乘法流水线开启，[500/500 输出匹配](fir4-kartik.log)。该测试在统计错误时仍走 `$finish`，还需核对日志。当前只核验连续流，未验收其余配置和 Vivado 扫描，也未确认带间隙的历史约定。作为候选保留，未判为功能失败。
* [adamchristiansen/axi5-ema-filter](https://github.com/adamchristiansen/axi5-ema-filter/tree/987e8a989d436ff8ab8d990522a94642f022594d) 说明书明确下游未就绪时会丢掉一个点，与本课需要在停顿期间保留结果的约定不同。仅静态复核。
* [dbids/fir_uvm](https://github.com/dbids/fir_uvm/tree/b02c2068a6e7b09ddbbaeaac80427d6af7005d7c) 的 fir/sim/Makefile 指向 VCS 与 URG，本机不具备原工具，未执行。
* [Karthiswaran-R 的可配置 FIR](https://github.com/Karthiswaran-R/Configurable-16-bit-FIR-Filter-with-DMA--Style-Stream-Interface/tree/7bc307ab5b097345091f154a83acfdb13bb89b99) 提交中 FIR/verif/Makefile.txt 为零字节，未定位完整的复跑文档。未执行。

## 实测准入边界

[完整流程结果](../acceptance/v29-fir4-full.log)和[注错复核](../acceptance/v29-fir4-live.log)作为候选记录保留，未纳入平台统计。默认入口只计三项未改动的上游自检，附加的 47,719 拍独立队列单列。临时注错在第 3 拍后首次破坏历史，第 7 拍出现错误有效结果，第 8 拍才交出错误数据。负例需同时满足三拍错误、两笔错误成交、正确定位和仿真器退出 1。

原版完整流程使用 Icarus 12.0、Python 3.11.13 和 Yosys 0.52。两份 Makefile 的全部目标通过，含作者旧版未在 120 秒内完成的组合 SAT 检查。五种子 V1/V2 同测 1,000,381 拍，V3 五种子额外 50,042 拍及 25 轮 102,400 次输出。厂商工具、板上时序和实物下载不在原生数字验证目标中。无显式时间单位、组合网络和 16 条 ROM 位宽提示保留在日志。逐位核验映射后 ROM 地址、连线和 143,360 个有效初始化位，未据此声称器件级时序或功能等价。

## 为什么先暂缓收录

补充检查 Basys 3 自检外壳时，原始 Vivado 2023.2 流程虽已布线并生成位流，[DRC 报告](fir4-drc.rpt)显示 20 条 REQP-1839 和 1 条 CHECK-3。报告触及单条规则的显示上限，不能把 20 当作问题总数。异步复位寄存器影响 RAMB36E1 地址或控制输入，默认静态时序没有覆盖该风险。这个问题不构成已观察到错误滤波输出的证据。未据此宣称实际板卡发生存储错误，未接触硬件。先保留候选，研究修订副本。
