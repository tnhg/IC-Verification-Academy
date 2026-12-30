# I²S 与 APB4 数字接口项目复核

2026-12-30。只检索档案和阅读数字协议相关文本，测试数据由 RTL 或验证代码产生。不下载音视频、波形示例或其他第三方媒体。

## 取样口径

`i2s-search.json` 保存 22 组 GitHub 仓库检索词、页号、每页上限和原始名字顺序。关键词包含 I²S、SystemVerilog、Verilog、VHDL、cocotb、self-checking、testbench、iverilog、GHDL、scoreboard 等。每组仅查第一页，属候选发现，可能包含同名无关项目、文档提及和派生仓库。V23 以前查过的 I²S 条目、V24 的查询与目录核验均纳入历史集合。

- 352 个返回记录按 owner/repo 统一小写去重，得到 312 个名字。
- 与 `research/count.py` 第 24 轮结束时的 2,883 个名字对比，重叠 121 个，净增 191 个，若只合并本组为 3,074 个。后续其他组须做集合并集。
- `i2s-trees.json` 的 35 个名字均来自这 191 个新增名字。按 GitHub 默认分支的最新提交与根树绑定，逐项核对固定提交的递归目录，排除重复根树后 34 棵。retroSoC/i2s 和 Emin017/i2s 指向同一提交及同一目录树。对根目录未见 LICENSE 的仓库采用保守分发判断，不由文件名推定具体授权。
- GitHub 接口先取 `GET /repos/{owner}/{repo}/commits?per_page=1`，再按该提交的 `commit.tree.sha` 请求 `GET /repos/{owner}/{repo}/git/trees/{sha}?recursive=1`。从固定提交逐个取必要的代码文本，按 Git blob 编号、字节数和 SHA-256 校验，没有下载整个仓库的压缩包。

## 两份原生试跑

[首选 APB I²S 子模块](https://github.com/Arvern-Silicon/arvern-ips/tree/6ec96869c094f97edbe229ecf536540741a1a7c3/apb_i2s) 来自 Arvern-Silicon/arvern-ips，根 BSD-3-Clause 许可证及共享模块均核对。仅引入该子模块的数字验证依赖，原生脚本与 RTL 未更改。`i2s-smoke.log` 是种子 71 的原生 tx_formats。完整普通回归 150 项中 138 通过、12 不适用。全配置扫描 325 项中 301 通过、24 不适用，48 个强制功能桶全命中。Verilator 默认静态检查及 12 组参数检查通过。完整代码覆盖运行 325 项，301 通过、24 不适用。豁免核查成功，不能把按源码位置合并的覆盖率套用于所有实例。详细复测命令与口径见平台 `labs/apbi2s/README.md`。

[另一个 SV 候选](https://github.com/kilpelaj/tt26c_spdif_to_i2s_kilpelaj/tree/cfd1fe5ef3ba7724622b557289dc63d68e461dfd/test) 的 Apache-2.0 许可、6 份 RTL、测试入口及相关说明共 10 份文件通过 Git 树核对。`i2s-rejected.log` 保留原生 `cd test && make -B` 的失败。测试台第 49 行使用的顶层名称没有对应定义，固定提交里的 project.v 仅声明异名空壳。未修补、未收录。

## 主动披露的限制

首选项目默认两项上游正例不会产生 `%t ns` 字样。扩大到普通回归与参数扫描，APB 的若干通过行也有硬编码时间后缀。Icarus 12.0 使用 100 ps 默认精度，原生测试台附加的 ns 后缀会使这些时间看起来大十倍。162 次原种子复跑中，2014 条 APB 读检查均有独立的时间、地址、数据交叉记录。格式修正后，保留其余模拟器正文完全一致。故障副本上游欠载自检打印 FAILED 却以 $finish 返回 0，须同时核对日志和退出码。以上均由教学脚本检查，原始档案保留，不宣称全部报告格式正确。

回归原生工具为 Icarus 12.0、Verilator 5.052、GCC 10.5.0。最初普通回归与扫描使用本地便携 Python 3.11.13。Verilator、课堂固定输入及时间核对运行在 WSL Ubuntu 20.04、Python 3.8.10。所有执行都使用临时副本，运行库通过平台已有缓存读取，未安装系统工具。
