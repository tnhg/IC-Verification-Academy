# 游程压缩项目筛选和复核

本轮重新核查了包路由器检索中留下的游程压缩器，并补充查找具有帧尾、计数上限和解压自检的工程。检索日期为北京时间 2026 年 12 月 30 日。

- [GitHub 查询](rle-search.json) 记录 9 次搜索，13 条命中，按名称去重后 11 个仓库。
- [候选快照](rle-snapshots.json) 记录 11 个 GitHub 默认分支归档的提交号、文件数、ZIP SHA-256 及根目录许可线索。GitLab 公开项目查询 11 次，24 条记录，去重后 23 个命名空间。部分 GitLab API 请求遇到限流，只有元数据、提交号和目录树都能获取时，才列入目录核查表。
- 5 个不同所有者的 verilog-rle 项目高度重复。按 ZIP 内相对路径排序，串联其中全部 11 个 .v 源文件的原始字节，5 份结果的 SHA-256 均为 `1b58b5099fd41a1eac0235008d27de05120a42b72ad0ba3f35b9c1885a0b77d4`。其中 4 个仓库连提交号也相同。检索命中数量不会当作独立工程数。

## 入选与实测

[vrctsssundaram/run-length-trace-compressor](https://github.com/vrctsssundaram/run-length-trace-compressor/tree/e7fedcefc39cfa2f8ed8e143160e30a5e23f5a0b) 使用 [MIT 许可](../../labs/rle/vendor/rle/LICENSE)。按默认分支 ZIP 中的提交号重新获取固定版本，确认 11 个文件的名称和字节均一致。完整目录、[逐文件摘要](../../labs/rle/source.json)、[运行代码与证据摘要](../../labs/rle/evidence.json) 随项目保留。

1. 审查 Makefile、CI、RTL、测试台和设计说明。原样运行 `make test` 和 `make synth`。Icarus 12.0 自检通过，Yosys 0.52 综合得到 398 个单元，两轮 CHECK 均为 0 问题。上游参考报告对应较早提交，本平台日志来自当前固定版本的本地仿真与综合。
2. 增加同值长帧和混合帧两组，实测输入共 74,898 个样本，交付 4,974 段，重建 1,401 帧。每条输出都通过解压、帧尾和精确分段检查。另加三种异步复位中断以及 265 拍定向测试。按原始自检加 4 个独立正例计 5 项通过。
3. 在临时 RTL 副本故意提前采用尚未接收的帧尾。第 256 拍 s_valid=1、s_ready=0，第 257 拍第一个输出有效但下游暂停，检查器在成交前就抓到错误的 m_last。负例到此结束。见 [完整正常日志](../../labs/rle/logs/rle.log)、[故障日志](../../labs/rle/logs/rle.fault.log)。
4. 离线审核在 Windows 与 WSL 通过。对 12 份人为改坏的日志和 6 份改坏的输出分别检查，全部拒绝。其中一份保持解压后的内容完全相同，把 256 拆成 254 加 2，仍被精确分段规则拒绝。

本实验验证的是 32 位流式硬件压缩器，解压由独立 Python 模型承担。覆盖范围不含硬件解码器、无帧尾输入的超时刷新、32 位计数器回绕、布局布线或器件时序。除入选工程外，下列候选均未执行仿真。

## 其他候选

| 来源 | 本轮静态结论 |
|---|---|
| [geraked/verilog-rle](https://github.com/geraked/verilog-rle) 及同名的 5ky9uy、lilili-lilili01、vehar、IngenicC 四份 | RTL 与测试台源文件相同。RLE_Set、RLD 和 Top 三个测试台主要写出像素文件，未见覆盖完整帧边界的自检。UART 回环有独立打印结果 |
| [pavan2415001/FPGA-RLE-Image-Compressor](https://github.com/pavan2415001/FPGA-RLE-Image-Compressor) | 有图像解码比对，结果打印到 Tcl 控制台。可保留作串口和图像多层验证候选 |
| [riaagarwal21/EFDR](https://github.com/riaagarwal21/EFDR) | 有按位激励和波形观测，未见针对解码内容的独立自动比对 |
| [TACO-compressionHardware/RLE_decompression](https://github.com/TACO-compressionHardware/RLE_decompression)、[Harmony142/RLE-DE1_SoC](https://github.com/Harmony142/RLE-DE1_SoC) | 未找到明确的顶层可再分发许可。前者的测试台按固定时限调用 $stop |
| [kgr-17/KV-Cache-Optimization-Accelerator](https://github.com/kgr-17/KV-Cache-Optimization-Accelerator) | 有多级验证和参考数据，范围涉及模型数据和存储系统，留待系统级项目单独复核 |
| [GitLab seojinygud/cnn-compression-with-cpu-fpga-co-design](https://gitlab.com/seojinygud/cnn-compression-with-cpu-fpga-co-design)、[Downtown-54/rlecompressor](https://gitlab.com/Downtown-54/rlecompressor)、[cam900/RLE](https://gitlab.com/cam900/RLE) | 抽查目录依次为仅有 README、C# 工程、C++ 软件。未见满足本轮条件的完整 RTL 工程 |
