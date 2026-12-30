# 第 12 版迁移题技术审校

核对了 `content/revisit.json` 原有 36 道题的题干、全部选项与解释。两处项目不一致已经改正，一处前提已补齐，36 道题的答案下标均可保留。合入后再检查了全部 42 道的课程 ID、三选项、答案下标和本表的一致性。题目与解析见[迁移题库](../../content/revisit.json)。

## 已补齐的镜像检查条件

**第 34 题 `uvm-ral-mirror`。** 旧题的“没有其他比较器”容易被理解成没有外部计分板。若地址映射启用了自动预测和读检查，前门读取本身就有机会检查镜像。新版已指定前门访问并关闭 check_on_read，答案 0 成立。

建议解释为 “UVM_NO_CHECK 跳过 mirror 自己的数值比较，题中的读路径也未启用检查。要发现此次差异，应在本次读取时指定 UVM_CHECK，或在读前保存期望值并独立比较。”

在本地 Accellera 2020.3.1 的 `reg/uvm_reg.svh` 第 2886–2900 行，保存镜像和显式比较由 `check == UVM_CHECK` 控制，其间仍会进入读路径。第 2332–2334、2360–2365 行另有检查，取决于本地映射的 `get_check_on_read()`、系统映射的 `get_auto_predict()` 和读状态。`reg/uvm_reg_map.svh` 第 598–600 行把两项默认设为 0。

## 两处已复核的修订

- **第 32 题 `timer-w1c`。** 旧题要求第 8、9 拍先后完成两笔清除。项目的 `labs/apbtimer/vendor/apbtimer/rtl/bridge.sv` 第 77–89 行在访问完成后退回 IDLE，不能连续两拍提交。新版用第 22、27、28 拍，与 `labs/apbtimer/logs/apbtimer.log` 第 68、73、74 行完全相符。第 27 拍在准备阶段到期，尚未清除。第 28 拍才有下一次提交。
- **第 35 题 `job-verdict`。** 初稿用了减法和按位或。新版改为加、与、异或、乘，与 `labs/uvm/alu/tb/alu_pkg.svh` 第 7 行、`labs/signoff/review.sv` 第 26–29、53–56 行一致。四笔是题设中的缩小场景，建议写“假设某次四笔小回归”以区分现成的八笔实验归档。

## 另两项措辞建议（均已采纳）

- **第 9 题 `plan`。** 读回旧值能查出持续到读时的误写。解释末句建议改为“再读回，检查该寄存器此时仍为 0x36。若连短暂变化也不允许，还需观察写使能或内部状态。”单次读回无法排除其他状态被影响。
- **第 11 题 `fifo`。** 开头补“同一时钟的同步 FIFO”。`labs/syncfifo/vendor/syncfifo/rtl/sync_fifo.v` 第 23–44 行按当前空满标志放行读写。`labs/uvm/async/rtl/async_fifo.sv` 第 75–95 行的读端依赖同步后的写指针，不能据此推出写后紧接的一拍就能读。

## 逐题独立推导

下标从 0 开始。UVM 引用相对 `content/uvm/core/src/`，版本固定在 `78c06547a2a0a29b3dc9dcafae62b75b2ff61544`。表中迁移场景按给定输入推演，实验档案仅作为对应机制的原始证据。

|序号|课程 ID|下标|核对依据|
|---:|---|---:|---|
|1|edge|2|沿前读初值和前两拍保存的值，依次是 0、1、0。|
|2|binary|0|0x96 为 1001 0110，最高位先发取 1001。见 `labs/sv/spi/Verilog/source/SPI_Master.v` 第 169 行。|
|3|reset|1|题设明确复位取消全部在途请求，清 A 后仍须比较 B。|
|4|logic|0|四态不等运算对两个相同的 01x0 返回 0。还应独立检查数据是否含 X 或 Z。|
|5|width|2|9 位和为 0x103，进位 1，低 8 位为 0x03。|
|6|handshake|1|第 2、3 拍各握手一次，重复的值也各算一笔。|
|7|nba|2|两个右值都在更新前求出，第一次交换后为 (0,1)，第二次回到 (1,0)。|
|8|monitor|1|第 1、4 拍清零，第 3、5 拍成交，局部计数为 2、1。|
|9|plan|0|写入和旧值不同的 A9 再读回，能观察误写造成的值变化。|
|10|score|1|要求至少成交一次，accepted 为 0 已违反用例目标。|
|11|fifo|0|沿前空拒读不拒写，写入 A 后下拍可读。适用范围见上。|
|12|mutation|2|第一拍同为 7。第二拍更新后分别为 0、7，才出现可观测差异。|
|13|objects|1|重新分配 tr 不改变第一项指向的原对象，依次读出 3、8。|
|14|random|2|0x20、0x24、0x28 加 7 都不超界。0x2C 加 7 为 0x33，排除。|
|15|uvm-phase|0|先完成自上而下的 build，再在 connect 连接。`base/uvm_common_phases.svh` 第 78、125 行。|
|16|uvm-factory|2|只匹配完整路径 top.west.d，east 仍为原类型。`base/uvm_factory.svh` 第 1631–1649、2295–2305 行。|
|17|uvm-analysis|0|每次广播逐一调用已连接的两端，各 4 次。`tlm1/uvm_analysis_port.svh` 第 83–94 行。|
|18|uvm-clone|1|把 9 再次复制给同一对象，两个队列项均读出 9。`base/uvm_object.svh` 第 961–981 行区分创建后复制和直接复制。|
|19|job-ticket|0|0x07 与 0x17 异或为 0x10，可定位 bit[4]，不能据此确定写入失败或后续超时原因。|
|20|uvm-finish-status|1|文本 exit 没有数字返回值。对照 `labs/factorylab/logs/fac-order-fault.log` 的 exit 与单独记录的 EXIT 0。|
|21|sv-sample|2|只有第三拍满足选中、使能、就绪，PSLVERR 同时为 1。对照 `labs/closure/tb.sv` 第 80–101 行。|
|22|id-order|0|ID 5 可先回，ID 3 应先取 41。此题限定有 ID 的单拍读，不能套到无 ID 的 AXI4-Lite 桥。|
|23|router-hold|2|左位 O1 被阻塞，下一拍继续保持有效、来源和数据。`labs/router2/timeline.sv` 第 39–46 行。|
|24|uvm-item-done|1|无参 item_done 没有提供响应，响应队列为空时仍等待。`seq/uvm_sequencer.svh` 第 315–332 行、`seq/uvm_sequence_base.svh` 第 1312–1318 行。|
|25|sva|2|第一拍触发的检查通过，第二拍又触发一次，第三拍从 6 变 7 失败。对应 `labs/assertions/src/backpressure.sv` 第 14 行。|
|26|job-coverage|1|排除两个未命中的非法格后，8 ÷ (12 − 2) = 80%。|
|27|sv-cross-plan|0|仅累计 3 拍 ACCESS 未就绪，SETUP、完成与后续 AXI 暂停分别处理。`labs/closure/tb.sv` 第 85–111 行。|
|28|uvm-objection|1|计分板确认最后一笔后再放下唯一的 objection，并给等待设超时。`base/uvm_phase_hopper.svh` 第 505–512 行。|
|29|uvm-check-tail|2|没有对应命令也会累加 fail，所以合计 3、实际比较 2。`labs/uvm/alu/tb/alu_classes/scoreboard.svh` 第 18–29 行。|
|30|sva-reset|0|异步 disable iff 可在沿间复位时取消旧检查。恢复后不续查。`labs/assertions/src/reset-guard.sv` 第 13 行给出语法，沿间脉冲是题设变式。|
|31|uvm-ral-map|2|按错误解码的读方向命中 STATUS。`reg/uvm_reg_predictor.svh` 第 172 行、`reg/uvm_reg_map.svh` 第 1515–1530 行。|
|32|timer-w1c|0|同一时序块先清后置，重合时最终为 1，单独清除后为 0。`labs/apbtimer/vendor/apbtimer/rtl/soc_top.sv` 第 91–101 行。|
|33|uvm-ral-predictor|1|地址索引决定移位量，高半字左移 16 位，拼得 0x1234ABCD。`reg/uvm_reg_predictor.svh` 第 211–219 行。|
|34|uvm-ral-mirror|0|默认关闭读检查时，NO_CHECK 跳过显式比较。开关条件见前文。|
|35|job-verdict|1|四笔仅覆盖三种操作。在总数固定的前提下，将重复的加法改为乘法并重跑。|
|36|job-signoff|2|同一配置独立比较 48 + 16 = 64 次。72 是写尝试数，不能计作读回次数。|

## 六道补题

`extra-revisit.json` 延用课程 ID 键及 q、options、answer、why 四个字段。六题都是课堂变式，未作为新增实验实测结果。

|课程 ID|下标|新情景和可查依据|
|---|---:|---|
|uart-bits|2|D0、D2、D5 置位组成 0x25，偶校验位为 1。`labs/uartvote/vendor/uartvote/rtl/uart_rx.v` 第 124、187 行。|
|uart-noise|0|D0 和 D5 的样本都一致地判错。0x96 异或 0x21 为 0xB7，六个 1 仍符合偶校验，两个标志都为 0。同文件第 119–129、181–199、207–215 行。|
|uvm-fac-type|1|重新赋值后 left 指向新基类，saved 仍持有派生类。5 与 3 按位与为 1，加法为 8。`labs/factorylab/src/fixture.sv` 第 6–24 行和 `base/uvm_registry.svh` 第 589–612 行。|
|uvm-fac-path|2|多写一次父路径导致实例规则失配，仍命中类型规则。`base/uvm_registry.svh` 第 614–633 行、`base/uvm_factory.svh` 第 1825–1829 行。|
|uvm-fac-order|0|每次创建按登记顺序找首条匹配。左路 6 + 3 = 9，右路 6 × 3 = 18。`base/uvm_factory.svh` 第 1356、1807–1825 行。|
|job-fac-review|1|假设一笔异或混入加法，比较数合格仍未达到定向目标。实际归档的加法组为 10000 笔全加，见 `labs/uvm/logs/alu.log` 第 101、121 行。独立计数见 `labs/uvm/checks/alu.sv` 第 12–27、40 行。|
