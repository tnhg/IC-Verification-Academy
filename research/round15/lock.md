# 为什么两条序列都拿到了锁，却没有一笔获准

一次探索试验中，A 在 18 ns 解锁。两条等待序列都报告自己持锁，也都报告自己受阻。20 ns 至 70 ns 驱动器连续六次取空，80 ns 看门狗终止仿真，进程退出码仍为 0。两组都没有完成读回，均判失败。这两份记录单列在研究目录，不计入课堂通过数，也不作为上游桥接工程的故障。

## 原记录怎么读

使用 Windows 上的 Vivado XSim 2023.2，仿真器标识为 SW Build 4029153，指定 `-L uvm` 和 `-sv_seed 1`，启动横幅为 UVM-1.2。AMD 的 [UG900 2023.2](https://docs.amd.com/r/2023.2-English/ug900-vivado-logic-simulation/Universal-Verification-Methodology-Support) 说明了随工具提供的预编译库。两组使用同一构建，区别仅在 `FAULT` 开关。

|探索输入|直接证据|结果|
|---|---|---|
|B 在 7 ns 调 lock，C 在 8 ns 调 grab|[第 70–79 行](exploration/lck-grab0.log#L70-L79) 显示 A 解锁后，B、C 各自的 own 和 blocked 同为 1|[第 80–91 行](exploration/lck-grab0.log#L80-L91) 取空六次，随后看门狗终止|
|B 在 7 ns 调 lock，C 在 8 ns 也调 lock|[第 71–80 行](exploration/lck-grab1.log#L71-L80) 出现同一现象|[第 81–92 行](exploration/lck-grab1.log#L81-L92) 同样未完成|

两条线程同在 18 ns 打印。不能根据这一时刻谁先打印判定谁有独占权。应继续检查各自的 `has_lock()`、`is_blocked()` 和下一次实际获准记录。原夹具见 [启动与驱动](exploration/old-src/fixture.sv) 和 [三条序列的行为](exploration/old-src/lck-grab.sv)。

## 两个实现的关键差异

[Accellera 发布页](https://www.accellera.org/downloads/standards/uvm) 提供 [UVM 1.2 类参考](https://www.accellera.org/images/downloads/standards/uvm/UVM_Class_Reference_Manual_1.2.pdf#page=432) 和 [UVM 1.2 官方源码包](https://www.accellera.org/images/downloads/standards/uvm/uvm-1.2.tar.gz)。查 `uvm-1.2/src/seq/uvm_sequencer_base.svh`。

1. 第 1180–1194 行可看到 lock 与 grab 在仲裁队列中的插入位置不同。第 1215 行解锁后调用授锁逻辑。
2. 第 676–689 行找出队首连续的锁请求，按当时的持锁表把它们分成受阻和未受阻两组。第 696–699 行才把未受阻的那一组加入持锁表。A 释放时，B 和 C 都有可能在同一轮筛选中通过。
3. 再看第 1122–1136 行。普通请求如果遇到一个既非自己也非其祖先的持锁者，就会受阻。B、C 互无亲属关系，各自持锁仍可被对方阻挡。这个过程可以解释实测。预编译库未做逐字节源码比对，不能由此认定供应商实现与发布包完全相同。
4. 精读版是 [Accellera 2020.3.1 的固定提交](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequencer_base.svh#L593-L616)。第 607–613 行每次调用只选一个未受阻的锁请求，随即登记持锁者。再申请时，[第 1086–1093 行](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/seq/uvm_sequencer_base.svh#L1086-L1093) 可看到已经变更的持锁表。这是源码对照，本轮未用该版本运行探索夹具。

核对用的 UVM 1.2 压缩包 SHA-256 为 `502a2e605ce552bfd9767803c7e99a053715b00f7a9c4c511c3fbfddfb30157c`。包内上列源文件 SHA-256 为 `66b7addbfd531ae8a5579d82e77865fab23259c17a87a43ee4d1dbf7d67133fd`。

## 课堂练习保留什么

[桥接项目定向序列](../../labs/uvm/bridge/tb/tests/axi_lite_seq_lib.sv#L58-L77) 的写和读分别申请序列项。原项目[按顺序启动](../../labs/uvm/bridge/tb/tests/axi_to_apb_base_test.sv#L36-L49)，通过的原始记录可查看 [bridge.log 第 134–141 行](../../labs/uvm/logs/bridge.log#L134-L141)。另用[单寄存器练习](../../labs/locklab/README.md)加入并发，明确区分三种风险。

- 写后过早解锁使另一条写入插到读之前。
- 子序列缺失父关系，最后数据相同却晚 10 ns。
- 单个紧急 grab 能改变随后一次取件的选择。A 在 10 ns 已获准，C 在 12 ns 拿到锁，A 的写仍在 15 ns 到达引脚。故障组省略 grab。正式课堂不同时排队两条锁请求。

建议把 sequencer 称为“序列仲裁器”，把 sequence item 称为“序列项”。lock 称为“按常规顺序申请锁”，grab 称为“从队首优先申请锁”。区分“锁获准”“序列项获准”“引脚受理”和“驱动器通知完成”。不要用“强制抢断”描述 grab。

## 单独复现探索记录

把 [old-src](exploration/old-src) 中的四份源文件复制到空的临时目录，在该目录运行下面的 PowerShell 命令。两次运行都预期触发看门狗，不要覆盖课堂源码或归档。不同实现的队列行为可能不同，判断依据始终是本次日志。

```powershell
xvlog -sv -L uvm fixture.sv
xelab -L uvm fixture -s lck_lab -mt 4 -timescale 1ns/1ps
Set-Content -LiteralPath test.args -Encoding ascii -Value '-testplusarg CASE=lck-grab'
xsim lck_lab -R -f test.args -sv_seed 1 | Tee-Object -FilePath first.log
Add-Content -LiteralPath test.args -Encoding ascii -Value '-testplusarg FAULT'
xsim lck_lab -R -f test.args -sv_seed 1 | Tee-Object -FilePath second.log
```
