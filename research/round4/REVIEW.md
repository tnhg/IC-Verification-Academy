# 算术 RTL 候选筛选记录

在 GitHub 检索除法器、整数平方根、浮点单元和乘法器，合并工作区已有候选。[本轮检索结果](search.json) 保存 7 个查询与 30 个返回仓库，[快照清单](snapshots.json) 记录实际打开检查的 10 个项目、各自提交、压缩包摘要和文件目录。10 个仓库均已核对快照内的 MIT 许可。只对通过源码和测试审查的除法器执行了完整验证，未对其余候选宣称运行成功。

| 仓库 | 审查结论 |
|---|---|
| [NDeekshitha25/Sequential-Restoring-Divider](https://github.com/NDeekshitha25/Sequential-Restoring-Divider/tree/6f6ba7d734315738e32ba3e8538aa9f8c6c3bdea) | 入选。上游包括 1 个穷举自检，增加了不同位宽、忙态、复位与负控，原版和教学副本均实测通过。 |
| [IObundle/iob-div](https://github.com/IObundle/iob-div) | 分数累积模块可额外增加商，配套测试却只用固定 10/3 并始终期待普通整数商。对比不符时仅打印。另一个测试随机除数允许 0。需重新校准判据再评估。 |
| [solufast/fixed_point_divider](https://github.com/solufast/fixed_point_divider) | 误差比较采用单侧差值，不足以排除负方向的大误差。 |
| [Zubrum/sqrt-verilog](https://github.com/Zubrum/sqrt-verilog) | 只有许可证、说明与 RTL，无独立自检。 |
| [Boris-Anyu/fpga-asm-square-root](https://github.com/Boris-Anyu/fpga-asm-square-root) | 测试台主要驱动时钟和一个数据，没有核对答案或主动结束仿真。 |
| [debtanu09/fmultiplier](https://github.com/debtanu09/fmultiplier) | 有 500 轮随机激励，缺少参考结果比较。 |
| [shahsaumya00/Floating-Point-Adder](https://github.com/shahsaumya00/Floating-Point-Adder) | 上游测试主要打印输出，未见可校验的最终自检结果。 |
| [frhnbadar/cla_adder](https://github.com/frhnbadar/cla_adder) | 有事务、随机化与覆盖组，但依赖完整的 SystemVerilog 类约束和功能覆盖。本轮不将其改写成弱化版 Icarus 测试。 |
| [apanteleev/fp32pipe](https://github.com/apanteleev/fp32pipe) | 留待深度审查。完整 CI 包含 VPI、RTL 与网表乘法器两种配置、定向与随机测试。尚未独立跑完全矩阵。 |
| [fortuneolose/cocotb-int8-dot-product-accelerator](https://github.com/fortuneolose/cocotb-int8-dot-product-accelerator) | 保留候选。CI 为定向烟测，需另外审查完整 cocotb 回归和不同板级封装的边界。 |

## 本轮实测证据

- [版本与范围](../../labs/divider/README.md)、[固定源码](../../labs/divider/source.json)、[教学副本](../../labs/divider/logs/divider.log)、[原始 RTL](../../labs/divider/logs/divider.upstream.log)、[注错证据](../../labs/divider/logs/divider.fault.log)。
- 从工作区根目录执行 `python labs/divider/run.py divider`，可加 `--upstream` 或 `--fault`。离线核对使用 `python labs/divider/audit.py`。
- 教学副本通过 3 项位宽静态检查和 6 项功能验证。原始 RTL 使用同一组功能验证，保留 Icarus 编译提示。未经修改的原始 RTL 不宣称 Verilator 静态检查通过。负例精确命中第二拍商和余数同时错误。
