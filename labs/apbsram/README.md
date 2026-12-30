# APB3 读一次没错，再读却错了

本实验使用 [avanikumar/apb-uvm-verification 固定提交](https://github.com/avanikumar/apb-uvm-verification/tree/912776f10e228f856ac2572d1f51f7df73307798) 的完整 12 份文件，保留 [MIT 许可](vendor/apbsram/LICENSE)。当前提交的验证环境采用 **SystemVerilog 定向测试和随机参考模型**。仓库名中虽有 UVM，UVM 是其后续计划。

## 快速复跑

从平台根目录运行。离线审计仅需 Python 3。仿真沿用本平台 Ubuntu-20.04 WSL 中的 Icarus Verilog 12.0 缓存，准备步骤见 `labs/newrtl/setup.sh`。所有临时改动在独立目录完成，运行结果写到 `.runs/`，随包的 `logs/` 保持不动。

```text
python labs/apbsram/audit.py
python labs/apbsram/test_evidence.py
python labs/apbsram/run.py apbsram
python labs/apbsram/run.py apbsram --fault
```

| 默认项目 | 正常 | 教学故障 |
| --- | --- | --- |
| 原定向测试 | 1,163 次检查全对 | 58 次错误 |
| 原随机测试，种子 1，3,000 轮 | 17,109 次检查全对 | 7 次错误 |
| 平台 48 拍探针 | 两次都读到 12345678 | 第二次读到 DEADBEEF |

默认成绩只计上游两项。两组原始测试即使比错，`vvp` 仍然返回 0。平台核对所有错值、报告和独立轨迹，注错时还要求探针在指定位置报错并退出 1，最终才会给出 DETECTED。

## 先看一笔 APB，再看内部三拍

APB3 访问先建立信号，下一拍进入 ACCESS。这个从设备的 PREADY 固定为 1，访问在 ACCESS 上升沿完成，片内 SRAM 仍需要三个时钟周期完成操作。地址以字节为单位，ADDR 寄存器保存的则是 SRAM 字索引。课堂探针只操作索引 9。

[正常日志](logs/apbsram.log) 与 [故障日志](logs/apbsram.fault.log) 的 `SRAM tick` 从 0 开始。第 t 拍的上升沿在 (t+1)×10 ns。每行的 phase、wr、addr、wdata、prdata、ready、err、start、finish 取自上升沿，之后各列取自沿后 1 ns。start 是通过检查的内部请求，finish 是本次操作即将完成。busy 和 done 分别是更新后的忙位和保持到清除的 DONE。sticky_err 是状态寄存器中的 ERR，err 则是 APB 引脚 PSLVERR。mode 是 SRAM 操作写位，held 保存 WDATA，rdata 是内部读出寄存器。cell 是只观测的内存字，未写入前为未知。

| tick | 发生了什么 |
| --- | --- |
| 2 | 同拍写 EN 和 START。旧 EN 为 0，请求未被接受，ERR 置位。 |
| 12、14、15 | 请求被接受，忙时写 WDATA 被忽略。第 15 拍提交 12345678。 |
| 21、23 | 新请求进入忙态后被复位中断。寄存器清零，原内存保留。 |
| 31、33 | 写入新的 WDATA，再发起读操作。 |
| 36 | 第一次读完成恰逢写 1 清 DONE，新事件优先。故障副本在此时额外写入 DEADBEEF，同时读出原数据。 |
| 38 | 主机读取 RDATA，故障仍未暴露给主机。 |
| 42、45、46、47 | 再次启动读。第 45 拍内部读出错误值，第 46 拍 SETUP 可见，第 47 拍 ACCESS 正式读错。 |

故障直接复用上游 [变体 X](vendor/apbsram/scripts/break_apb.sh#L65)。[sram_ctrl.sv](vendor/apbsram/rtl/sram_ctrl.sv#L23) 原件在 done 且 wr 时写入，变体去掉 wr，读操作也写内存。非阻塞赋值在当前沿先取旧数据，因此同址第二次读才能揭露这个问题。

## 复跑完整回归

```text
python labs/apbsram/extended.py ci
python labs/apbsram/extended.py mutants
python labs/apbsram/extended.py seeds
python labs/apbsram/extended.py all
```

最后一条依次执行前三项。全量流程重复运行数百次仿真，耗时高于默认两项。新输出位于 `.runs/extended/`。

* **ci** 沿用 [上游工作流](vendor/apbsram/.github/workflows/sim.yml) 的原始编译、定向和随机自检以及两套变异测试，同时复查不传参数的定向注错入口。上游 README 里把随机回归列在计划区，命令示例还将通配符写成了 `rtl/\*.sv`。实际执行以同提交 CI 的 `rtl/*.sv` 为准。
* **mutants** 先验证正常测试，再按原脚本中的 22 条替换规则逐个从干净副本生成故障。要求变体有变化、两种测试都成功编译、仿真正常结束，并各自给出明确不相等的首错和非零错误数。[证据](logs/mutants.json) 中 directed.seed 为 0 表示未传种子，random.seed 是实际复现种子。原脚本每个变体至多尝试 40 个随机种子，首错即停。本批全部在种子 1 检出。变体 M 的编译器提示组合块常量选择将把所有位计入敏感列表，退出码为 0，日志单列 compile_note。不能把编译、超时或缺失通过标记直接算作检测。
* **seeds** 单独重跑 1 到 200 各种子，再用 [Python 模型](stimulus.py) 对照每项检查次数和事件计数。[逐种子记录](logs/trials.json) 共 3,430,103 次检查，与 [原始汇总](logs/random.log) 一致。每个种子的 3,000 轮包含空拍、复位和可能发起多次访问的分支。代码取随机数低 7 位再对 100 取余，分支权重并不均匀。随机测试台上电时通过层次路径将 SRAM 清零，后续复位只复位寄存器和操作状态。课堂探针保留 SRAM 上电未知值。

全量 78,735 次成功启动，77,862 次正常完成，873 次忙时复位中断。最后十拍等待足以排空。碰到第 23 拍那样的复位时，启动可计入，正常完成的数量不会增加。这里的九种事件计数并非完整功能覆盖率，也不表示 22 个故障穷尽了所有可能错误。
