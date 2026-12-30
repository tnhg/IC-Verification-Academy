# UVM 源码精读

91 个主题以约 1,843 分钟的阅读与动手练习为起点。第 1–10 课从请求与引脚的关系进入组件树、阶段调度、工厂、配置和仿真收尾。第 11–16 课追踪序列与驱动器的交互，第 17–21 课讨论观测、数据所有权、覆盖与比较，第 22–31 课跟进寄存器模型与复位检查。第 32 课练习审核一次回归能否算通过。第 33–35 课在 [报告专题](reporting.json) 中继续查阅消息过滤、报告计数与捕获器。第 36–38 课在[序列专题](sequence.json)中学习仲裁、响应 ID 与随机种子，并可对照 [XSim 双轨记录](../../labs/seqflow/README.md)定位交易时序错误。第 39–42 课在[对象专题](objects.json)中追踪复制、比较、实例创建与差异报告。配合[嵌套对象实验](../../labs/objects/README.md)读日志，并在[编程工坊](../../labs/methods/README.md)补全方法。第 43–46 课在[收尾与签核](signoff.json)中对照阶段结束回调、末笔漏检、中止和退出码。用[六份实测记录](../../labs/signoff/README.md)独立判断当次结果是否可以接受。第 47–50 课在[配置专题](config.json)中跟踪作用域、类型、句柄和通知。对照[双通道实验](../../labs/configlab/README.md)的正常与注错日志，观察某个驱动器读到的虚接口与实际引脚结果。

第 51–53 课在[随机化专题](random.json)跟踪授权、宏展开和发送前回调。对照[三组实验](../../labs/randomlab/README.md)，分开核对计划值、求解返回、驱动取件与有效采样。若看不懂无解的条件，可先做[四道约束练习](../../labs/constraints/README.md)。

第 54–56 课在[事件专题](event.json)读 `uvm_event` 的等待、数据和复位。结合[三组通知实验](../../labs/eventlab/README.md)比较 5 ns 和 15 ns 发生的两次触发。留意 `reset()` 对数据句柄的处理，在 XSim 预编译 UVM 1.2 和所读参考实现之间有差异。学完后尝试给 SPI 监视器设计保留每一帧的交付路径。

第 57–59 课在 [TLM 队列专题](tlm.json)讨论查看、移除、保留对象和拒收。结合[队列回放](../../labs/tlmlab/README.md)区分重复读取、对象复用和未能入队。最后回到 SPI 监视器和记分板，按尝试、接受、取走、比对分别列计数。

第 60–62 课在[工厂专题](factory.json)中追踪类型注册、实例匹配与替换顺序。结合[三通道实测](../../labs/factorylab/README.md)比较登记规则、返回类型和真实运算，辨认替换落错路径或时机的后果。

第 63–65 课在[排空时间专题](drain.json)里追踪最后一次释放、并行等待和重新申请。用[三组实测](../../labs/drainlab/README.md)对照源计数和父级总数，最后回到异步 FIFO 判断最后一笔是否真的比较过。

第 66–68 课在[部分写入与预测](byte.json)里区分字节使能、字段边界与重复发布。[三组真实寄存器实验](../../labs/bytelab/README.md)使用 16 位教学模块和 UVM 显式预测器。SPI 的八位寄存器映射与 AXI GPIO 掩码是两个独立的项目依据。

第 69–71 课在[序列锁专题](lock.json)中追踪锁获准、子序列身份和紧急锁请求。对照[三组 XSim 记录](../../labs/locklab/README.md)，给出读回值和采样时间。多条锁请求同时排队时存在[版本差异](../../research/round15/lock.md)，不能把某个预编译库的结果推广到所有版本。

第 72–74 课在[打包专题](pack.json)中追踪字段次序、位序和字节填充。用[实测的 SPI 采样沿](../../labs/packlab/README.md)检验本地往返正确能否证明兼容。实测使用 XSim UVM 1.2，2020.3.1 的布局和工具诊断见[版本复核](../../research/round16/pack.md)。

第 75–77 课在[分析端口专题](tap.json)里追踪订阅路径与同拍回调，练习复位清账。先读 [XSim UVM 1.2 的三对记录](../../labs/taplab/README.md)，再用[信用桥](../../labs/credit/README.md)的复位种子 710 核对入站、出站与取消笔数。信用桥实跑使用 Verilator 适配的 UVM 2020.3.2。

第 78–80 课在[同步屏障专题](barrier.json)追踪等待人数、自动重置和复位时的唤醒。用[跨时钟观察实验](../../labs/barrierlab/README.md)区分两名进程到场和两侧都正确交付。以[四相握手项目](../../labs/cdcbus/README.md)的采样沿为准，实验观察任务在每个关键沿后 1 ns 记录结果。

第 81–83 课在[字段宏专题](field.json)跟踪自动比较、打印与打包的标志判断。用[三组 XSim 对照](../../labs/fieldlab/README.md)观察单独改动地址和时间戳。手写比较方法可以另外处理时间容差。实测与源码所对应的 UVM 版本分别标注。

第 84–86 课在[虚拟序列](vseq.json)中区分写入通知、总线成交、等待两个分支结束和主动停止。读[原异步 FIFO 的六组实验](../../labs/vseqlab/README.md)时，跟随同一笔数据到读口和计分板。

## 来源和适用范围

- [Accellera 发布页](https://www.accellera.org/downloads/standards/uvm)列出各版本。[本课程固定使用的 GitHub 提交](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544)对应版本 2020.3.1。该版本的目标标准为 IEEE 1800.2-2020。请同时参阅[项目说明](core/README.md)与[实现差异](core/DEVIATIONS.md)。
- `core/` 保留上游的完整 `src/` 和 `compat/`、根目录说明、[Apache 2.0 许可](core/LICENSE.txt)和[原作者声明](core/NOTICE.txt)。排除了上游生成的 HTML 文档目录。源文件保持上游字节内容，中文课程和索引单独保存。下载的 GitHub 提交归档 SHA-256 为 `48e2f4ae3e9341c354b11e9c4a20ce24cc5ef7e6f87e05a8061386b611324422`。
- 本目录是阅读资料。平台实跑项目的库版本、仿真参数和通过条件以各自日志为准。特别是 XSim 自带 UVM 1.2 与本目录的实现细节和行号有差异。建议沿公开方法和参数对照。寄存器章节包含 SPI 项目的实测数据及另行设计的推演练习，推演练习未作为已运行工程计数。

## 如何读一课

1. 先读问题，写下会被调用的方法、输入值与预期结果。打开源码窗口，对照高亮行看判断条件和返回路径。
2. 把方法放回具体项目。例如阅读 ALU 时，先从顶层传入的虚接口走到监视器，再沿端口找到覆盖收集器和记分板。关联练习中的项目路径以 `labs/uvm/` 为起点。
3. 完成练习并答题。答错时，在源码中找一条能反驳自己原答案的语句。最后用实际回归记录检查判断是否适用。

## 更新和复核

`manifest.json` 保存[上游 Git 树](https://api.github.com/repos/accellera-official/uvm-core/git/trees/78c06547a2a0a29b3dc9dcafae62b75b2ff61544?recursive=1)中所收文件的 blob 标识。使用 Python 3.10 或更新版本，从工作区根目录运行以下命令。它离线核对 192 个文件的字节内容、课程锚点和题目格式。更换上游版本后，需重新核对所有路径、关键行与问答内容。

```powershell
python content/uvm/check.py
```

第 87 课在[分析端口](broadcast.json)追踪同一笔数据的两个接收者。用[广播实测](../../labs/broadcast/README.md)观察 16 次发布与 32 次回调，并对照[传参课](../../research/round24/handles/README.md)中的句柄赋值。源码为 2020.3.1，广播课堂运行使用 XSim UVM 1.2。

第 88–89 课精读[单寄存器位检](bash.json)。跟踪每次翻转的依据和免检位，核对[原始 APB 引脚记录](../../labs/bashlab/README.md)。观察一份存在且值为零的资源是否能让整项位检跳过。课堂实验使用 XSim 的 UVM 1.2，精读锚点对应 Accellera 2020.3.1。

第 90–91 课查 [预测钩子与读比较](pred.json)，结合 [XSim 五组实验](../../labs/predlab/README.md)，逐笔看清读检查与镜像更新的先后顺序。安装版 UVM 1.2 与 Accellera 2020.3.1 的文件、行号和报文不同，详见[版本对照](../../research/round29/pred-evidence.md)。
