# RTL 开源项目筛选记录

## 已审核并实跑

在 GitHub 上按验证框架和接口类型检索，优先选择能给出明确通过条件、代码许可、可重跑源码和自动检查的项目。四个入选仓库的准确版本、入口数及复跑方法见 [实验说明](README.md)。仅收录实际跑完且通过检查的课程。

| 项目 | 审查重点 | 上架条件 |
|---|---|---|
| verilog-uart | 上游 cocotb 未逐字节比较。旧 MyHDL 用例带内容检查。 | 加入独立计分板并用错误注入验证其有效性。 |
| verilog-wishbone | 直接读模型内存，检查起始偏移、写入长度与相邻字节。 | 所有 19 个入口通过，确认各脚本输出的场景齐全。 |
| verilog-i2c | 两个真实地址模型与不存在的地址覆盖应答和异常。 | 上游 9 个入口全部通过，解决端口零常量位宽告警后复跑。 |
| verilog-lfsr | 有软件参考模型和注入前后对照，含位宽与实现方式交叉配置。 | 所有 48 个 cocotb 配置及 15 个 MyHDL 入口全部通过。 |

## 已下载但尚未进入课程

- [verilog-axis](https://github.com/alexforencich/verilog-axis/tree/48ff7a7e2ef782cf778d47910cf85835c64b1bce) 和 [verilog-axi](https://github.com/alexforencich/verilog-axi/tree/516bd5dadc3365b7f9e225d2af8fe0b8d804fe53) 取得源代码并查看测试布局，全量回归尚未完成，未计入通过数。

## 其余检索线索

GitHub 的 [cocotb testbench language:Verilog](https://github.com/search?q=cocotb+testbench+language%3AVerilog&type=repositories) 检索本次返回 38 个结果。以下是依仓库名去掉大量同名镜像、再筛选主题后的 25 条后续线索。只表示检索命中，未通过代码、许可及仿真审核。

- [chiggs/oc_jpegencode](https://github.com/chiggs/oc_jpegencode)
- [djdgctw/first_cocotb_testbench](https://github.com/djdgctw/first_cocotb_testbench)
- [sjalloq/cocotb-regfile](https://github.com/sjalloq/cocotb-regfile)
- [mnasser431998/bfu_dif_fft_rtl](https://github.com/mnasser431998/bfu_dif_fft_rtl)
- [lkwq007/Sokoban-FPGA-core](https://github.com/lkwq007/Sokoban-FPGA-core)
- [ShwetaKiranTotla/Micro-processor-Design-Verification](https://github.com/ShwetaKiranTotla/Micro-processor-Design-Verification)
- [Cosmos257/cocotbext-roopa-lin](https://github.com/Cosmos257/cocotbext-roopa-lin)
- [rajdeep13-coder/HiL-Flight-Controller-Core-Verilog](https://github.com/rajdeep13-coder/HiL-Flight-Controller-Core-Verilog)
- [RDSik/verilog-transceiver](https://github.com/RDSik/verilog-transceiver)
- [JoseIuri/cocoTB_FFT](https://github.com/JoseIuri/cocoTB_FFT)
- [fyyhy444/first_cocotb_testbench](https://github.com/fyyhy444/first_cocotb_testbench)
- [nagarprashray/Testbench-Mutation-testing](https://github.com/nagarprashray/Testbench-Mutation-testing)
- [ZZAAHID/axi4-lite-comparator-ip](https://github.com/ZZAAHID/axi4-lite-comparator-ip)
- [SudeepJoshi22/Valid-Ready-Interface](https://github.com/SudeepJoshi22/Valid-Ready-Interface)
- [shaikniha11/UART-Verification-using-cocotb](https://github.com/shaikniha11/UART-Verification-using-cocotb)
- [anquiii/sync-fifo-verification](https://github.com/anquiii/sync-fifo-verification)
- [Karthikeyan564/udp-network-stack-on-fpga](https://github.com/Karthikeyan564/udp-network-stack-on-fpga)
- [smitarekar/systolic-mm-accelerator](https://github.com/smitarekar/systolic-mm-accelerator)
- [SamirMitha/axi_streaming_fifo](https://github.com/SamirMitha/axi_streaming_fifo)
- [Molidier/bitty-tt10](https://github.com/Molidier/bitty-tt10)
- [cetinonelge/Basic-computer1](https://github.com/cetinonelge/Basic-computer1)
- [Pratham7767/-riscv3-core](https://github.com/Pratham7767/-riscv3-core)
- [snowice824/rv32i-fpga-soc](https://github.com/snowice824/rv32i-fpga-soc)
- [Pratham7767/Uart-Core](https://github.com/Pratham7767/Uart-Core)
- [RDSik/si5340-config-loader](https://github.com/RDSik/si5340-config-loader)
