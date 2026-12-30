# 两笔交易的去向

接着事件实验 `evt-data` 做。在那里，消费者来晚了，事件对象只给出最近一次通知。这里把 A5 和 3C 交给队列，核对一笔交易在哪一步消失、重复或改变。三个场景都由平台编写，只运行 UVM 测试台，不包含硬件 DUT，不计入外部项目数。

## 先做一次纸面推演

用两张纸分别写 A5 和 3C。第一组在 5 ns 和 15 ns 依次入队，20 ns 才第一次读。先看第一张，放回原位。21 ns 拿走最前面一张。把**看到的值**和**真正拿走的纸**分别写下来。再做以下两组。

| 练习 | 两组共同的约定 | 正常组 | 故障组的首个分歧 | 首次读数不同 |
| --- | --- | --- | --- | --- |
| tlm-peek | 容量 2，存字节 | 连续两次 get | 20 ns 只 peek，不移走 | 21 ns 又读到 A5，3C 仍在队列里 |
| tlm-snapshot | 分析端口接分析 FIFO，存对象句柄 | 每次发布前 clone | 5 ns 发布 live 本身 | 20 ns 读到 3C。15 ns 第二次赋值已经改变首项所指的对象 |
| tlm-full | 容量 1，15 ns 两组都拒收 3C | 保管 3C，21 ns 重试 | 21 ns 跳过重试 | 22 ns try_get 返回 0，没有有效字节 |

第二组可以改用两张只写“去看 live”的纸。把 live 对应的字节从 A5 改为 3C，两张纸都指向同一个位置。第三组只给 FIFO 一个位置，另用一张纸代表发送方手里被拒收的 3C，把它留到有空位时再试。

## 运行和审计

从仓库根目录执行。真实运行需 Python 3.10 或更高版本，以及 PATH 可找到的 Vivado 2023.2 的 xvlog、xelab、xsim 和预编译 UVM 1.2。离线审计只需 Python 标准库。

```text
python labs/tlmlab/run.py tlm-peek
python labs/tlmlab/run.py tlm-snapshot
python labs/tlmlab/run.py tlm-full
python labs/tlmlab/run.py all
python labs/tlmlab/audit.py
python labs/tlmlab/test_evidence.py
```

每个实验会跑一遍正常组和一遍带 FAULT 参数的故障组。在 `.build` 内创建独立临时目录，共用同一次编译和展开的快照。用例之间各起一次 XSim 进程，种子为 1。脚本把最近一次输出留在 `.build`，不覆盖课程归档。`run.py all --audit` 与 `audit.py` 都只查归档。维护者有意重建归档时可执行 `python labs/tlmlab/run.py all --record`，通过核验后一起更新六份日志和 `evidence.json`。日志保留命令、返回码和输出，工作目录与库安装路径已做归一化。

成功标记 `PASS <id> ... negative_control=detected` 要求正常组零 UVM_ERROR、故障组恰有一条 TLM_CHECK，且两组均有完整的操作、计数、结束记录。故障组里 XSim 也可能返回 0，故不能只看进程返回值。工具在预编译库中报告一次 XSIM 43-4468 的 randc 位宽警告，测试台只使用固定字节，不调用随机化。脚本不会忽略其他求解器或仿真器诊断。

## 读懂每一条证据

- `TLM_QUEUE` 给出容量 size 与初始占用 used。普通队列的容量为 2 或 1，分析队列的 size=0 指没有固定上限。
- `TLM_OFFER` 是一次原始提交，`TLM_RETRY` 表示后续重试或明确跳过。ok=1 表示这一步完成了写入。阻塞式 put 在返回后记录，try_put 直接使用返回值。分析端口 write 没有返回值，实验中没有并发消费者，因而用调用前后 used 增加 1 来核对。skip 代表未调用方法。
- `TLM_READ` 记录读取尝试。ok=0 时不使用输出参数，用 -- 占位。读取成功才统计 reads，只有移走条目才统计 taken。
- 仅在对象题里解释 shared 和 same。shared 比较发布的句柄是否与监视器的 live 相等。same 只在第二次读取对象时比较两次 get 返回的句柄。其他位置的 same=0 是占位值。
- `RESULT` 给出 accepted、reads、taken、pending 和两次成功读数。初始为空且没有中途清空时，accepted − taken = pending。除此之外，还要求 accepted=2，按序读到 A5、3C，并移走全部条目。网页据日志推演队列内容，逐步对照真实 used。队内对象的名称用于教学追踪。

`src/fixture.sv` 第 13–18 行实现单字节复制，第 33–41 行建队列并连接分析端口，第 44–51 行记录读取，第 69–76 行作统一检查。100 ns 时仍未结束则由看门狗中止。课堂用单线程和固定延时隔离因果。换成多个并发生产者时，不能把查询到的容量当作已预留空间。

`audit.py` 用 Python 列表和对象引用独立推演，逐行核对时间、顺序、API、成功状态、容量、字节、句柄比较和汇总，再核验命令、源码摘要、诊断、结束时间、UVM 报告和日志摘要。`test_evidence.py` 只在内存里破坏输入，覆盖两组对调、混合构建、数据改写、跳过操作、额外错误及不完整报告。

## 课程与真实项目

中文导读和课堂代码为平台编写。英文实现参阅固定的 [Accellera uvm-core 2020.3.1](https://github.com/accellera-official/uvm-core/blob/78c06547a2a0a29b3dc9dcafae62b75b2ff61544/src/tlm1/uvm_tlm_fifos.svh)。第 132–163 行对照 get/peek，第 165–176 行追踪拒收，第 255–287 行分析对象入队。课堂仿真实际加载 Vivado 的 UVM 1.2，导读行号只对应上述固定的 2020.3.1 版本。

- 继续读 `labs/uvm/alu/tb/alu_classes/scoreboard.svh` 第 18–29 行，结果回调如何取走一条命令。
- 再读本地教学副本 `labs/uvm/spi/TB/spi_gpio_scoreboard.sv` 第 39–68、81–98、123–126 行。这里把期望状态复制到新对象，再尝试入队。真实监视器常常无法让硬件重放引脚动作，发生拒收时项目会主动报告错误。
- 岗位课 `job-tlm-review` 采用同一个 SPI 项目的 GPIO_STABLE 记录，让学员说明哪些重复写允许引脚保持不变。实验中的三个故障均为课堂注入，不代表关联项目存在这些故障。
