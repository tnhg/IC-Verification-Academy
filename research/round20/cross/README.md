# 同步 FIFO 满写的两次独立观测

本组补充材料给 full-witness、env-filter 和 past-valid 三道 SystemVerilog 预测题提供可核对的实测依据。配套实验只演示有限长度的穷举仿真，未运行形式证明器。

## 用到哪些原件

- [项目固定提交中的 sync_fifo.v](https://github.com/sindhelohitaksh/sync-fifo-verilog/blob/910320179f77c9fd10a5a360f47b815938b0eb7d/rtl/sync_fifo.v#L29-L37) 在第 29–32 行计算正常满标志和占用量。第 34–38 行保留了 BUG_1 宏，特意让满时的写请求继续推进指针。第 46–51 行在时钟上升沿处理同步复位。
- 直接从 [已收录的原始 RTL](../../../labs/syncfifo/vendor/syncfifo/rtl/sync_fifo.v) 构建，文件 SHA-256 为 `7b1ab9727ee093893913ee981fd2a597c606581f7b7f78e72dabb620b2463026`。其 [MIT 许可](../../../labs/syncfifo/vendor/syncfifo/LICENSE) 和 [提交清单](../../../labs/syncfifo/source.json) 保留于原项目。无需另行下载或修改上游文件。
- [XSim 探针](probe.sv) 采样原版和仅开启 BUG_1 的同一份 RTL。[正常](normal.log) 与 [变体](fault.log) 包含实际命令、工具版本、引脚记录及退出状态。采集脚本移除了临时目录和工具安装目录前缀。XSim 探针只打印观测数据，判定由 [verify.py](verify.py) 独立完成。
- 项目的 [Icarus 采样台](../../../labs/syncfifo/witness.sv) 和 [实测日志](../../../labs/syncfifo/logs/witness.log) 另行生成。两边都从空开始、容量为 2，读使能为 0。XSim 每拍的写数据为 5A，Icarus 的写数据为 A0 加拍号。比较限于两边共同记录的控制与占用状态，不比较写入的数据和存储内容。

## 两套实测如何对齐

字符串按从左到右的顺序输入，每个字符对应一个非复位上升沿。每条输入前有同步复位。用三元组“输入长度、十进制掩码、串内拍号”对齐。长度和掩码要一起看，三拍的 111 和四拍的 0111 对应的掩码都为 7。串内拍号从 1 开始。

| 对齐量 | XSim | Icarus |
|---|---|---|
| 轨迹键 | h、mask、n | n、mask、t |
| 当前写请求 | PIN 的 wr | TRACE 的 wr |
| 本拍上升沿更新前的计数 | PIN 的 count | TRACE 的 pre |
| 本拍上升沿更新前的满标志 | PIN 的 full | TRACE 的 full |
| 本拍上升沿后 1 ns 的计数 | AFTER 的 count | TRACE 的 after |

XSim 两组各 28 条轨迹、96 个非复位沿。长度 2、3、4 对应 4、8、16 条输入，合计 2×4 + 3×8 + 4×16 = 96 拍。Icarus 两组各 124 条，覆盖长度 2 到 6。两次比对各核对 96 个沿，四个共同观测字段全部相符。Icarus 的长度 5、6 缺少对应的 XSim 记录，脚本只核对这些额外行的顺序和结构。

以 1110 为例，查 h=4、mask=14。在第 3 拍的 PIN 中，wr=1、count=2、full=1。该拍 AFTER 的正常计数为 2，变体计数为 3。第 4 拍 PIN 仍可采到 2 和 3。独立检查沿后状态会在第 3 拍发现错误，要求下一次采样保持的断言则在第 4 拍报告。两者指向同一次错误写入。

## 复核命令

从仓库根目录运行。前两项为离线验证，不启动仿真器。

```text
python -B research/round20/cross/verify.py
python -B research/round20/cross/test_evidence.py
python -B labs/exercises/run.py full-witness
python -B labs/exercises/run.py env-filter
python -B labs/exercises/run.py past-valid
```

XSim 复跑使用 Vivado 2023.2 的 xvlog、xelab、xsim。若使用 `python -B research/round20/cross/verify.py --live`，脚本会在本目录下独立构建两组探针，先校验逐拍值再交叉核对，全部通过才会更新本目录两份实测日志。可传 `--icarus 文件路径` 对照其他符合上述格式的 Icarus 记录。

[test_evidence.py](test_evidence.py) 在内存里删除、重复或替换预测实验的输出行、采样字段、断言时间和源行，再逐位破坏 XSim 的共同观测字段，要求独立模型和跨工具对照分别拒绝。原始证据保持不变。两类拒绝是不同检验对同一批坏数据的反应，数量不能当成新增的工程用例。

## 三道题分别能说明什么

1. **full-witness** 在每条输入上只保留第一次满写。WITNESS 是显式触发记录，ap_keep 与 ap_control 使用同一前件，在下一采样检查正常与故障计数。XSim 日志中 1110、1111 的 CAUGHT 分别在 1185、1235 ns，启动比它们早 10 ns。末拍刚触发的检查先登记 pending，再进行下一次初始化。这里不靠空成功动作的输出次数推断触发率。
2. **env-filter** 用 SV 循环筛选四拍的 16 个写请求串。仿真时间为 0，循环中的 n 表示建模的拍号。它不执行原生 assume 或 cover 求解。保留的轨迹数相同，仍可能分别出现没有前件、触发但尚未判断、已经看见反例三种结果。
3. **past-valid** 用同步复位建立两段业务。第 4 拍断言被禁用，第 5 拍仍可取得第 4 拍的 blocked。未保护规则在 45 ns 误报，第 8 拍 75 ns 两条规则都有效检查。该课演示一拍历史，工程中还需按具体需求处理多拍历史、异步复位和在途事务。
