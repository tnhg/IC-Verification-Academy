# 芯验学堂

面向第一次接触数字电路和 IC 验证的学习者。平台只监听本机，课程、源码、项目和日志都在当前目录。Windows 下双击 **启动芯验学堂.cmd**。也可运行以下命令，打开 [学习总览](http://127.0.0.1:38180/)。

```powershell
python server.py --open
```

## 从 GitHub 下载

在仓库首页选择 **Code → Download ZIP**，解压后进入包含 `server.py` 的目录，用 Python 3.10 启动。课程页面中的 127.0.0.1 链接需要先在自己的电脑上启动服务。阅读课文、查看已有日志和进行浏览器推演无需安装仿真器。重新运行硬件仿真需要下文列出的对应工具，仓库不含工具安装包。

本次公开快照取自第 30 轮。第三方源码的许可证与归属声明保留在对应目录。公开副本已将多端口存储器实验的 XML 主机名及相关归档的本机账户信息匿名化，更新相应校验值。原始采样值、时序和实验判定均未变动。

## 新手的前 20 分钟

1. 用约 12 分钟完成[第一课](http://127.0.0.1:38180/#/lesson/edge)。把第 3 拍 D 改为 0，先看沿前值，再看沿后值。答对自测后点反馈里的新手练习。
2. 用约 8 分钟完成[第一次找错](http://127.0.0.1:38180/#/first)。先选两边的灯色，找到第一处差异，试着让三种错误都报警。下载带有真实行号的 Markdown 缺陷记录。学习进度自动保存在当前浏览器。
3. 下次从首页继续做[项目自测](http://127.0.0.1:38180/#/project/traffic/quiz)，或[回看换向时刻](http://127.0.0.1:38180/#/project/traffic/replay)。本机重跑按钮需要主动点击。上述时间为教学估算。

第一次想写 SV 时，进入[只在握手那一拍计数](http://127.0.0.1:38180/#/workshop/fire)，直接点“推演 8 组输入”。把第 4 组与第 8 组放在一起看，找出哪一个信号能让相同的 valid 和 ready 得出不同结论。在表达式里补上这个条件，再用“编译并验证”取得仿真成绩。没有 Icarus 也能在浏览器练习推演。

## 第二天怎样继续

- 启用了每日计划时，首页优先给出当天安排。复习已读课不会额外增加全站课时。第一天的交通灯找错有自己的保存记录。
- [30 小时入门主线](http://127.0.0.1:38180/#/core)里只浏览不会打断当前课堂。已经勾选或填写过的小作品重新打开时从未完成步骤继续，五步做完后转到收尾自测。点击指定步骤仍能返回检查。作品草稿和 12 周任务各自保存。

## 遇到看不懂的代码时

- 搜索“工厂覆盖”“UVM_NOCOMPARE”“时间精度”或“响应槽”直达相关课程。也可以搜文件名，或用空格组合两个词，如“RAM 复位”。

- [复位课](http://127.0.0.1:38180/#/lesson/reset)示范了 6 个就地解释。点带虚线的词，查看它在当前语句中的意思。可以把讲解追加到笔记，或者去补读。用“回到原课”返回原来那一段。在课文顶部可关闭虚线。34 课共 180 个讲解点，可点击 181 处。代码复制保留原文。
- 全站搜索支持笔记里的文字。点笔记结果直接打开编辑框，点“写笔记时”回到相关段落。缓存、曼彻斯特、售货机和 APB4 回放会记下正常或注错模式与当前拍，其他交互控件只保存阅读位置。
- 从间隔复习打开原文，可回到原订正题。首页“接着读”单独保留主课的最近段落。补读、查词和保存笔记均不计实验成绩。

## 建议的第一小时

1. 在[第一课](http://127.0.0.1:38180/#/lesson/edge)点击第 3 拍的 D，观察时钟沿之前与之后的 Q。答错的题会进入复习列表。
   想先看一个短项目，可以接着[数绿灯的拍数](http://127.0.0.1:38180/#/lesson/light-count)，答题后进入交通灯实战。点「对比配时」，找出两组灯第一次不同的时刻。此处可直接阅读实测记录。
2. 从[第一周任务](http://127.0.0.1:38180/#/weeks/1)学会把 0xC1 展成八位。打开 [SPI 主机](http://127.0.0.1:38180/#/project/spi-master) 的源码和实测日志，填写采样卡。作品会自动保存在浏览器里。
3. 进入 [SV 实验台](http://127.0.0.1:38180/#/practice)预测交换半字节的结果，再运行一次真实仿真。回到项目页点“本机重跑”，答对自测后才计为实战通关。
4. 尝试[故障定位训练](http://127.0.0.1:38180/#/debug/spi-master)，区分正常结束和内容正确。打开 [FIFO 波形实验室](http://127.0.0.1:38180/#/wave)，修改写请求和读请求，核对参考模型与 RTL。

## 从基础练到检查器评审

目前有 272 节课、44 个在本机通过所列验证任务的项目、41 个项目故障案例和 514 条术语。1,700 个正常入口中有 1,259 个来自同一套 AXI4-Stream 工程，其余 43 个项目合计 441 个。该统计包含不同种子的重复运行、4 个模型测试和 4 个 MESI 形式验证任务。147 个课堂实验单独计算，包括 93 道代码预测题、4 道功能覆盖实验、6 道检查器编程题、4 道激励设计题、4 道约束练习、4 道 UVM 方法编程题、5 项记分板实训、4 个断言调试实验、4 道 SVA 编程题、6 个计分板场景、7 个桥接器补测场景和 6 个签核案例。第 5 周另有四步 UVM 组装，使用同一份双口 RAM 硬件，独立记录课堂进度。

| 想回答的问题 | 路径 |
| --- | --- |
| 触发器更新时，为什么等 #0 仍看到旧值？ | [改四拍 D](http://127.0.0.1:38180/#/lesson/edge) → 展开“对照 XSim 实测” → [读非阻塞赋值](http://127.0.0.1:38180/#/lesson/nba) |
| 改了一位，日志为什么仍写着 C1？ | [在四种模式里改位](http://127.0.0.1:38180/#/lesson/spi-echo) → [从 SPI 主机源码查第 75 行](http://127.0.0.1:38180/#/project/spi-master/core-1-3/file-0) → [比较两次独立波形](research/round29/spi-byte/README.md) |
| 三份 UVM 报错都要交给设计同事吗？ | [先查预测钩子](http://127.0.0.1:38180/#/lesson/uvm-pred-hook) → [对照读前与读后镜像](http://127.0.0.1:38180/#/lesson/uvm-pred-check) → [写交接结论](http://127.0.0.1:38180/#/lesson/job-pred-review) |
| 总线数值正确，就一定只有一个人在驱动吗？ | [先看 Z 在哪里丢失](http://127.0.0.1:38180/#/lesson/sv-miso-release) → [找出重叠的驱动](http://127.0.0.1:38180/#/lesson/sv-miso-share) → [预测三种判据的结果](http://127.0.0.1:38180/#/practice/miso-share) |
| 同一个存储字，为什么第二次才读错？ | [跟踪两次读](http://127.0.0.1:38180/#/project/apbsram) → [核对启动数](http://127.0.0.1:38180/#/lesson/apbsram-counts) → [核查变体检出](http://127.0.0.1:38180/#/lesson/apbsram-mutations) → [写缺陷单](http://127.0.0.1:38180/#/debug/apbsram) |
| 串行写少了一位，还会改寄存器吗？ | [对照 SPI 的四根线](http://127.0.0.1:38180/#/lesson/spi-edge) → [看写入脉冲](http://127.0.0.1:38180/#/lesson/spi-commit) → [找出第一处错误](http://127.0.0.1:38180/#/debug/spislave) |
| 写进 1 又读出 0，为什么位检报错数仍为 0？ | [读两轮翻转](http://127.0.0.1:38180/#/lesson/uvm-bash-flip) → [检查免检策略](http://127.0.0.1:38180/#/lesson/uvm-bash-mask) → [写评审意见](http://127.0.0.1:38180/#/lesson/job-bash-review) |
| 遥控信号总长一样，接收结果怎么会错？ | [先量静默](http://127.0.0.1:38180/#/lesson/nec-envelope) → [看两帧的地址](http://127.0.0.1:38180/#/lesson/nec-snapshot) → [追反码错误](http://127.0.0.1:38180/#/debug/nec) |
| 第三帧少了一次中断，怎么查？ | [读串行字](http://127.0.0.1:38180/#/lesson/sv-word-start) → [核对发送队列](http://127.0.0.1:38180/#/lesson/apbi2s-stream) → [看清除与置位同拍](http://127.0.0.1:38180/#/lesson/apbi2s-irq) → [评审覆盖率](http://127.0.0.1:38180/#/lesson/job-apbi2s-coverage) |
| 画面为什么从中途变了？ | [看低电平窗口](http://127.0.0.1:38180/#/lesson/sv-pulse-window) → [逐点核对画面](http://127.0.0.1:38180/#/project/vga) → [定位首错](http://127.0.0.1:38180/#/debug/vga) → [比较四次编译](http://127.0.0.1:38180/#/lesson/job-first-pixel) |
| 为什么只想换左路，却把右路也换掉了？ | [工厂四步练习](http://127.0.0.1:38180/#/lesson/uvm-factory) → [核对实例路径](http://127.0.0.1:38180/#/practice/fac-path) → [重排登记规则](http://127.0.0.1:38180/#/practice/fac-order) |
| 子序列返回时，FIFO 已经读完了吗？ | [写口通知与成交](http://127.0.0.1:38180/#/practice/vsq-ready) → [先返回的一路](http://127.0.0.1:38180/#/practice/vsq-join) → [分清取消和完成](http://127.0.0.1:38180/#/practice/vsq-stop) → [核查收尾](http://127.0.0.1:38180/#/lesson/job-vseq-review) |
| 为什么有些地址要排队，有些会写坏数据？ | [四路地址实验](http://127.0.0.1:38180/#/lesson/sv-bank-map) → [谁先访问](http://127.0.0.1:38180/#/lesson/banks-contend) → [哪个响应在等待](http://127.0.0.1:38180/#/lesson/banks-response) → [评审 32 路实测](http://127.0.0.1:38180/#/lesson/job-bank-study) |
| 同一随机种子为什么要记录编译方式？ | [从四笔到一万笔](http://127.0.0.1:38180/#/weeks/6) → [ALU 运行对照](http://127.0.0.1:38180/#/lesson/job-alu-probe) → [写一张可复现的缺陷单](http://127.0.0.1:38180/#/debug/uvm-alu) |
| 只差 1 ps，比较能发现吗？ | [时间精度](http://127.0.0.1:38180/#/lesson/sv-time-precision) → [自动比较](http://127.0.0.1:38180/#/lesson/uvm-field-compare) → [SPI 中断容差](http://127.0.0.1:38180/#/lesson/job-field-review) |
| 第一次接 UVM，要先接哪条线？ | [认识两条路径](http://127.0.0.1:38180/#/lesson/firstuvm-route) → [启动和连接](http://127.0.0.1:38180/#/assemble/1) → [从读写追到比较](http://127.0.0.1:38180/#/lesson/firstuvm-clock) → [采样与收尾](http://127.0.0.1:38180/#/assemble/3) |
| 复位中误写了一个字节，何时才能发现？ | [读懂单端口 RAM](http://127.0.0.1:38180/#/lesson/memuvm-path) → [区分内部状态和端口返回](http://127.0.0.1:38180/#/lesson/memuvm-reset) → [运行三个原版种子](http://127.0.0.1:38180/#/project/memuvm) → [写缺陷单](http://127.0.0.1:38180/#/debug/memuvm) |
| 记分板会不会把两处错误一起漏掉？ | [判断成交](http://127.0.0.1:38180/#/scorecode/score-fire) → [队列两端](http://127.0.0.1:38180/#/practice/opposite-ends) → [四段合跑](http://127.0.0.1:38180/#/scorecode/score-all) → [写评审意见](http://127.0.0.1:38180/#/lesson/job-score-review) |
| 漏回能不能提前发现？ | [到期规则](http://127.0.0.1:38180/#/lesson/sv-due-cycle) → [动手搭一套 SV 环境](research/round17/transfer.md) → [核对五条观测路径](http://127.0.0.1:38180/#/practice/due-cycle) |
| 两种仿真器都抓到 10 组错误，结论一样吗？ | [两个采样沿](http://127.0.0.1:38180/#/lesson/cdc-sample) → [四相握手](http://127.0.0.1:38180/#/project/cdcbus) → [复核故障组](http://127.0.0.1:38180/#/lesson/job-cdc-tools) |
| 少跑几项测试，哪些检查还在？ | [信用桥排队](http://127.0.0.1:38180/#/lesson/credit-queue) → [复位时清账](http://127.0.0.1:38180/#/lesson/credit-return) → [用 19 份记录选回归集](http://127.0.0.1:38180/#/lesson/job-credit-selection) |
| 为什么覆盖率达到 100%，还有测试失败？ | [合并命中位](http://127.0.0.1:38180/#/practice/hit-union) → [逐拍观察](http://127.0.0.1:38180/#/lesson/apb-scoreboard) → [筛选三份回归](http://127.0.0.1:38180/#/project/apbscore) |
| 发完能解包，还可能送错地址吗？ | [算移位窗口](http://127.0.0.1:38180/#/practice/frame-tail) → [查位序](http://127.0.0.1:38180/#/practice/pck-order) → [查时钟数](http://127.0.0.1:38180/#/practice/pck-align) → [核对字段](http://127.0.0.1:38180/#/practice/pck-swap) |
| 两个错误的期望值和实际值都相同，应该合单吗？ | [回归定位](http://127.0.0.1:38180/#/lesson/job-triage) → [查计数 B](http://127.0.0.1:38180/#/runs/triage/count-b) → [对照 D 的修复结果](http://127.0.0.1:38180/#/runs/triage/count-d) |
| 价格是 50，投 49 再投 1 应当收到几个找零信号？ | [一次按键](http://127.0.0.1:38180/#/lesson/vending-buttons) → [售货机实测](http://127.0.0.1:38180/#/project/vending) → [余额饱和](http://127.0.0.1:38180/#/practice/coin-cap) → [按位读金额](http://127.0.0.1:38180/#/practice/bcd-read) |
| 自己刚写的寄存器，为什么读到另一个值？ | [提前解锁](http://127.0.0.1:38180/#/practice/lck-pair) → [子序列](http://127.0.0.1:38180/#/practice/lck-child) → [紧急请求](http://127.0.0.1:38180/#/practice/lck-grab) → [并发评审](http://127.0.0.1:38180/#/lesson/job-lock-review) |
| 为什么 CPU 读回正确，主存仍被写坏了？ | [缓存行与冲突](http://127.0.0.1:38180/#/lesson/cache-lines) → [合并字节](http://127.0.0.1:38180/#/practice/mask-expand) → [对照脏行写回](http://127.0.0.1:38180/#/project/cachewb) |
| 为什么硬件值和镜像只差一个字节？ | [适配器使能](http://127.0.0.1:38180/#/practice/byt-mask) → [跨字节字段](http://127.0.0.1:38180/#/practice/byt-field) → [重复预测](http://127.0.0.1:38180/#/practice/byt-repeat) |
| 为什么第一次就取错，三拍后才报错？ | [拆两个半位](http://127.0.0.1:38180/#/lesson/manchester-pairs) → [推演四个沿](http://127.0.0.1:38180/#/practice/enable-delay) → [对照链路记录](http://127.0.0.1:38180/#/project/manchester) |
| 测试已经结束，最后一笔去了哪里？ | [找到该等的组件](http://127.0.0.1:38180/#/practice/drn-path) → [并行排空](http://127.0.0.1:38180/#/practice/drn-overlap) → [复核末笔是否比对](http://127.0.0.1:38180/#/lesson/job-drain-review) |
| 采样有噪声一定收错了字节吗？ | [手排 8E1](http://127.0.0.1:38180/#/lesson/uart-bits) → [对照三点判决](http://127.0.0.1:38180/#/project/uartvote) → [找到错误起点](http://127.0.0.1:38180/#/debug/uartvote) |
| 为什么整轮通过，实际却没有全做加法？ | [查看路径](http://127.0.0.1:38180/#/practice/fac-path) → [两条规则谁先命中](http://127.0.0.1:38180/#/practice/fac-order) → [评审定向回归](http://127.0.0.1:38180/#/lesson/job-fac-review) |
| 随机请求能覆盖缓冲区的最后一个字节吗？ | [四个对齐地址](http://127.0.0.1:38180/#/constraints/addr-set) → [推导 89 个组合](http://127.0.0.1:38180/#/lesson/sv-range) → [编辑边界并补测](http://127.0.0.1:38180/#/constraints/byte-range) |
| 随机化已经失败，为什么引脚上还有数据？ | [先挡住失败请求](http://127.0.0.1:38180/#/practice/rnd-guard) → [检查 RNDFLD](http://127.0.0.1:38180/#/practice/rnd-macro) → [追踪字段改写](http://127.0.0.1:38180/#/practice/rnd-hook) → [评审激励](http://127.0.0.1:38180/#/lesson/job-random-review) |
| 计数最多是 255，第 256 个样本放在哪？ | [手工拆段](http://127.0.0.1:38180/#/lesson/rle-count) → [看满段和帧尾](http://127.0.0.1:38180/#/project/rle) → [定位提前出现的尾位](http://127.0.0.1:38180/#/debug/rle) |
| 两个出口只有一个就绪，能收新包吗？ | [先画两个位置](http://127.0.0.1:38180/#/lesson/router-slots) → [看第 3、4 拍](http://127.0.0.1:38180/#/project/router2) → [找出最早误放行](http://127.0.0.1:38180/#/debug/router2) |
| 两个接口都读到了，为什么数据只走一条线？ | [先拆开读 get](http://127.0.0.1:38180/#/lesson/sv-typed-slot) → [追踪引脚](http://127.0.0.1:38180/#/practice/cfg-route) → [检查改线通知](http://127.0.0.1:38180/#/practice/cfg-refresh) → [评审接线](http://127.0.0.1:38180/#/lesson/job-config-review) |
| 定时器正在倒数，写入新周期后会从头开始吗？ | [区分两个寄存器](http://127.0.0.1:38180/#/lesson/timer-reload) → [追到 APB 实际写入](http://127.0.0.1:38180/#/project/apbtimer) → [排查提前重装](http://127.0.0.1:38180/#/debug/apbtimer) |
| 两块棋盘一样，为什么胜负判错了？ | [读九位信号](http://127.0.0.1:38180/#/lesson/ttt-bits) → [写位置掩码](http://127.0.0.1:38180/#/practice/line-mask) → [看第 48 笔和 9 种故障](http://127.0.0.1:38180/#/project/ttt) |
| 为什么接收方没准备好，数据却变了？ | [认识暂存与提交](http://127.0.0.1:38180/#/lesson/nmea-commit) → [定位第 5 拍](http://127.0.0.1:38180/#/project/nmea) → [复核八轮种子](http://127.0.0.1:38180/#/lesson/job-seed-evidence) |
| 八次比较会不会还漏了一笔？ | [按交易编号对账](http://127.0.0.1:38180/#/lesson/job-verdict) → [审核六份日志](http://127.0.0.1:38180/#/runs/signoff) → [导出第 12 周作品](http://127.0.0.1:38180/#/weeks/12) |
| 黄灯结束后，另一边能马上绿吗？ | [从第 0 拍开始数](http://127.0.0.1:38180/#/lesson/light-count) → [播放两组灯色](http://127.0.0.1:38180/#/project/traffic) → [查漏掉的一拍](http://127.0.0.1:38180/#/debug/traffic) |
| A1 出现在两拍里，发送了几次？ | [拆出每个字节](http://127.0.0.1:38180/#/lesson/sv-slice) → [检查有效掩码](http://127.0.0.1:38180/#/project/axiswide) → [按包对账](http://127.0.0.1:38180/#/lesson/stream-score) |
| 为什么历史记录都变成最后一条？ | [画出类句柄](http://127.0.0.1:38180/#/lesson/sv-value-ref) → [写第一段 UVM 方法](http://127.0.0.1:38180/#/methods/write-copy) → [修复订阅者](http://127.0.0.1:38180/#/methods/write-keep) → [练习代码评审](http://127.0.0.1:38180/#/lesson/job-review-method) |
| 连续 5 个 1 能命中几次？ | [画两个重叠窗口](http://127.0.0.1:38180/#/lesson/overlap) → [自己设计激励](http://127.0.0.1:38180/#/stimulus/drive-pattern) → [区分误报和漏报](http://127.0.0.1:38180/#/project/seqdet) |
| 同样有停顿，为什么只查出一个错误？ | [变异测试](http://127.0.0.1:38180/#/lesson/mutation) → [修改请求掩码](http://127.0.0.1:38180/#/stimulus/drive-rr) → [写一份复现报告](http://127.0.0.1:38180/#/lesson/job-reproducer) |
| UVM 序列返回时，硬件已经接收了吗？ | [仲裁选择](http://127.0.0.1:38180/#/practice/seq-arb) → [观察握手](http://127.0.0.1:38180/#/practice/seq-done) → [按编号取响应](http://127.0.0.1:38180/#/practice/seq-id) |
| 软件清除与定时器到期同拍，谁优先？ | [拆解写通道](http://127.0.0.1:38180/#/lesson/axi-lanes) → [推演状态位](http://127.0.0.1:38180/#/lesson/w1c-priority) → [定位丢中断](http://127.0.0.1:38180/#/debug/axigpio) |
| 两个占空比相同的波形都正确吗？ | [拖动 PWM 波形](http://127.0.0.1:38180/#/lesson/pwm-phase) → [查第 0 拍](http://127.0.0.1:38180/#/debug/pwm) → [跑完 11 项检查](http://127.0.0.1:38180/#/project/pwm) |
| 写地址 4 时，地址 0 为什么变了？ | [双口 RAM](http://127.0.0.1:38180/#/lesson/ram-ports) → [对照写入前后的数据](http://127.0.0.1:38180/#/project/ram) → [定位地址混叠](http://127.0.0.1:38180/#/debug/ram) |
| CPU 从哪条指令开始算错？ | [看符号扩展](http://127.0.0.1:38180/#/lesson/signed-load) → [逐条看写回](http://127.0.0.1:38180/#/lesson/retire-trace) → [右移注错](http://127.0.0.1:38180/#/debug/rv32i) |
| 如何自己写一句检查条件？ | [检查器工坊](http://127.0.0.1:38180/#/workshop/fire) → [让 X 明确判失败](http://127.0.0.1:38180/#/workshop/strict) → [区分错误响应](http://127.0.0.1:38180/#/workshop/response) |
| 授权了一路，是否就满足公平性？ | [三路仲裁](http://127.0.0.1:38180/#/lesson/rr-rotate) → [单拍授权检查](http://127.0.0.1:38180/#/workshop/one-grant) → [下一拍怎么错了](http://127.0.0.1:38180/#/debug/rr) |
| 为什么错误的商也能通过等式？ | [四拍试除](http://127.0.0.1:38180/#/lesson/div-steps) → [写不会截位的检查](http://127.0.0.1:38180/#/workshop/div-check) → [看忙态和复位实测](http://127.0.0.1:38180/#/project/divider) |
| 没有打印，检查还在工作吗？ | [逐笔过滤](http://127.0.0.1:38180/#/practice/report-filter) → [只显示一次却数了三条](http://127.0.0.1:38180/#/practice/report-action) → [追踪捕获器](http://127.0.0.1:38180/#/practice/report-catcher) |
| 读请求能否插队返回？ | [多 ID 保序](http://127.0.0.1:38180/#/lesson/id-order) → [操作两种计分板](http://127.0.0.1:38180/#/reorder/cross-id) → [找漏回的最后一笔](http://127.0.0.1:38180/#/reorder/missing) |
| 同一组波形为什么会在不同拍报错？ | [同拍断言](http://127.0.0.1:38180/#/assertions/same-cycle) → [次拍断言](http://127.0.0.1:38180/#/assertions/next-cycle) → [复位取消](http://127.0.0.1:38180/#/assertions/reset-guard) |
| 读操作成功就说明复位正确吗？ | [追踪复位源码](http://127.0.0.1:38180/#/lesson/uvm-ral-reset) → [预测字段值](http://127.0.0.1:38180/#/practice/reset-fields) → [读取 RTL 寄存器输出](http://127.0.0.1:38180/#/practice/reset-check) |
| 如果硬件和参考模型一起算错呢？ | [手算负半单位](http://127.0.0.1:38180/#/lesson/fixed-round) → [修订版矩阵阵列](http://127.0.0.1:38180/#/project/systolic) → [定位等待期间的数据覆盖](http://127.0.0.1:38180/#/debug/systolic) |

### 用 12 件作品学会解释验证结论

从[入门主线](http://127.0.0.1:38180/#/core)开始。每次约 30 分钟，每件分五次完成，12 件共 60 次。只读选定片段即可，预计共约 30 小时。它与下面的完整日程使用同一批课程材料，个人作品进度独立计算。时间是教学预算，未做完整真人计时。

1. [第一件作品](http://127.0.0.1:38180/#/core/1/1)先推导一帧 SPI 的八位采样表。[查首笔发送](http://127.0.0.1:38180/#/core/1/3)时点击行号，加入自己的证据摘录。在第 5 步对照实测，再回答追问。
2. [背压下的双路包](http://127.0.0.1:38180/#/core/8/1)、[桥接器的覆盖缺口](http://127.0.0.1:38180/#/core/9/1)、[答辩陈述](http://127.0.0.1:38180/#/core/12/1)依次练习定位首差、判断遗漏、说明验收边界。可以先写自己的稿子，再展开示范。
3. 每件作品都能导出 Markdown。点摘录行号可回原文。导出前重核所引文件的版本、内容和行号。自评会检查必要栏目与单选题，文字质量需要自己或同伴复核。课程归档不能当成本人复跑的证明。

### 从规格写出第一份测试计划

在[测试计划实训](http://127.0.0.1:38180/#/plans)里，给每个测试点选验收约定、输入、信号、独立检查和覆盖条件，手算结果，再挑出最能支撑判断的一行记录。每组练习还需要做一次关闭评审。可导出 Markdown。评审会核对选项、数值和证据行，文字意见由学员自行或交给同伴复核。

- [SPI](http://127.0.0.1:38180/#/plans/spi-plan/1)分开检查线上位序和带片选的两字节窗口。比较器报错时也要核对人为修改的内容。
- [UART](http://127.0.0.1:38180/#/plans/uart-plan/1)把三点采样的判决与最终交付分开验收。
- [同步 FIFO](http://127.0.0.1:38180/#/plans/fifo-plan/1)先按沿前占用推导获准操作，再从沿后状态检查结果。三个计划共 7 个测试点和 3 次关闭评审，单列于课堂实验之外。

### 按自己的时间学

已设日程时，首页显示下一项的用时。下面的日程条汇总当天剩余时间。自测反馈区可以直接回到日程、小作品或测试计划。仅浏览进阶课会保留原有主线。

打开[每日计划](http://127.0.0.1:38180/#/study)，选择每次 15、30、45、60 或 90 分钟和有空的日子。12 周对应 12 个主题，每个主题可以花多周。初次使用时，30 分钟档的第一天先读时序，再做交通灯找错，共约 20 分钟。下一课需要 14 分钟，留到下个学习日。调整节奏或暂时停学不会丢掉已有进度。

- [完整主题](http://127.0.0.1:38180/#/study/outline)按依赖关系安排 1,097 步。每步最多 15 分钟，全部内容约 218 小时 59 分钟。只读模式暂缓 44 次项目复跑，需要仿真的编程题可以自记已读，切回复跑模式时仍要完成实验。时间均按任务估算，未计额外复习、仿真等待与反复调试。
- 课程、项目、实验和作品仍用各自的通过条件。读文件、看日志等可自行标记和撤销。自记不会写入项目重跑、实验通过或课时完成记录。可导出未来最多十个学习日的 Markdown 清单。
- [间隔复习](http://127.0.0.1:38180/#/study/review)从答对课程或项目自测后开始计时，按 1、3、7、14 天逐轮复习。答错后从订正重新开始。每天优先安排最多两道回忆题，可以自己多做。153 个主题另有换场景的题，其余自测重新排列选项。实验错题仍回到实验台处理。旧版未记录日期的答题不追算到期。
- 12 周任务菜单会返回上次编辑的作品。主题中的课程可能提前安排在需要它的项目前面，重复使用的工程只安排一次完整通读。

共安排 12 周作品任务。学习者可自由查看任意课程。课程或项目旁的分钟数为教学估时，实际仿真时间取决于本机。进入侧栏底部“本地学员”可导出或合并学习备份。浏览器数据按访问地址区分，建议一直使用上面的 127.0.0.1 地址。导入备份会保留已有作品，避免覆盖正在填写的内容。作品集可单独导出 Markdown。

## 从手动采样走到覆盖率评审

1. 先读[编号 31 的两份独立记录](http://127.0.0.1:38180/#/lesson/sv-funnel)。理解为什么能生成、被抽到、硬件实际接收和记入覆盖表需要不同证据。再打开[采样实验](http://127.0.0.1:38180/#/bins/bin-gate)，尝试纠正一次错误的 100%。
2. 在[同步 FIFO](http://127.0.0.1:38180/#/project/syncfifo)先预测第 1、6、9 拍的读写。进入[获准操作的覆盖表](http://127.0.0.1:38180/#/bins/bin-space)，把六格的请求表变成四格的获准表，再[改变门槛](http://127.0.0.1:38180/#/bins/bin-twice)，用 12 拍激励让每格至少命中两次。
3. [从七笔里选四笔](http://127.0.0.1:38180/#/bins/bin-waits)，补齐读写、响应和等待区间的交叉。把选择带到桥接器回归页，预览后再启动真实项目。最后写一份[覆盖率评审](http://127.0.0.1:38180/#/lesson/job-bins-review)。
4. 对照 [UVM 事务队列](http://127.0.0.1:38180/#/lesson/uvm-tlm-peek)，在[句柄复用](http://127.0.0.1:38180/#/practice/tlm-snapshot)和[队满拒收](http://127.0.0.1:38180/#/practice/tlm-full)两种情况下尝试推翻“队列空了就没有漏检”。

## 从两次采样写出一份缺陷单

1. 在[背压找错](http://127.0.0.1:38180/#/assertions/backpressure)选出发生违例的那一拍。换到[路由器断言实验](http://127.0.0.1:38180/#/properties/keep-word)，先看“起始实测”。明明在第 4 拍抓到了故障，为什么还有两种输入会漏报？
2. 让两路输入带相同数据，考虑还要保持哪个字段。修改后点“检查写法”。若本机有 XSim，点“仿真两组”，将结果附到项目排查记录。[四道题的复现说明](labs/properties/README.md)列出了语法和边界。
3. 在[路由器排查](http://127.0.0.1:38180/#/debug/router2)选对证据，填写期望、实际、关闭条件。预览后下载 Markdown 或追加到[第 7 周作品](http://127.0.0.1:38180/#/weeks/7)。41 个故障题均支持生成带双组日志依据的缺陷单。修改后请再加入一次，保留原版本。第 7 周作品可定位每个版本，或回到对应案例继续写草稿。归档与新仿真分别标明来源。

想换一个硬件场景，可以在[电源域时序图](http://127.0.0.1:38180/#/project/power)找出最后一拍有效应答，核对沿后状态和下一拍的报警。若困惑于测试台里的“等待”，从[同一纳秒的两次操作](http://127.0.0.1:38180/#/lesson/uvm-event-slice)进入 UVM 源码，完成[事件预测](http://127.0.0.1:38180/#/practice/evt-slice)，再把两次通知和两次读取分别画出来。

## 从有限轨迹到形式验证

1. 用[满写见证](http://127.0.0.1:38180/#/lesson/sv-full-witness)区分触发和判定。直接展开课堂 XSim 记录，再核对独立 Icarus 的沿前计数。二进制输入 1110 在后者是 mask=14。
2. 在[最短反例练习](http://127.0.0.1:38180/#/lesson/job-bound)中禁止连续两拍写入。依次观察 4、5、6 拍，把触发数、待定数和完成判定的轨迹数写进第 10 周作品。[两种工具的实测说明](research/round20/cross/README.md)列出独立采样方法。
3. 打开[MESI 状态探索器](http://127.0.0.1:38180/#/project/mesi)，查 C1 持有独占写权限时另一份缓存读缺失的结果，再查看注错反例。读[证明复核](http://127.0.0.1:38180/#/lesson/mesi-proof)时，先标明哪些输入被假设排除。

## 第一次自己写随机约束

先读[连续访问的边界](http://127.0.0.1:38180/#/lesson/sv-range)，再打开[约束练习](http://127.0.0.1:38180/#/constraints/byte-range)。选“误排”中的编号 200，手算末字节，改正比较符。列举检查全部 256 种编码，随后在本机编译并仿真。展开逐笔记录，找一个重复样本。选中剩余未见组合，指定一笔补测。可以下载完整 SV、日志、Markdown，或把本次实跑结果加入第 5 周作品。

[四题说明](labs/constraints/README.md)列出支持的语法、计划分母和已知边界。预览和归档均无需模拟器，也不会登记通过。编译使用 XSim 2023.2。刷新前请下载想保留的实跑记录，学习备份保存草稿、种子、进度和已附入作品的报告。

## 第一次把 UVM 接到 RAM 上

先看[测试台的启动过程](http://127.0.0.1:38180/#/assemble/1/week-5)。每步有两处代码选择，九个源码片段和十二个日志定位点可随时查看。两处都答对才会记入日程。可以先对照归档，遇到想验证的时间点再运行该步固定的 XSim 场景。四步完成后，导出 Markdown 或追加到第 5 周作品。重载页面后只保留组装进度，个人重跑状态留在本次页面。

第三笔同址读写展示了采样时间与日志时间的差异。第四笔驱动后序列已经返回，比较尚未完成。再去[第 5 周](http://127.0.0.1:38180/#/weeks/5)选择 FIFO 的实际运行，核对测试名、监视器路径和计数。第 6 周把这些检查迁移到单端口 RAM，重新确认复位、读使能和保持规则。

## 第一次自己写 UVM 方法

在[记分板实训](http://127.0.0.1:38180/#/scorecode/score-fire)先用手算判断是否成交。点“这段代码由谁调用”查看请求和响应各自的路径。每个单题只换一个方法，最后用当前四段草稿合跑。测试台故意包含 13 组应判失败的响应或空运行。既检查 19 组收尾结论，也检查 74 拍队首、计数和配对结果。归档可离线学习，个人实跑使用 XSim 2023.2 的 UVM 1.2。测试台提供输入，实际硬件另见 [ALU 工程](http://127.0.0.1:38180/#/project/uvm-alu)。

在[方法工坊](http://127.0.0.1:38180/#/methods/write-copy)查看带错示例实测，找到第 2 项的包尾字段。补上复制语句，点“检查语法与预览”，确认方法进入了完整测试台。再点“编译并仿真”，等 XSim 回传 8 条记录。可查看每条记录的输入、预期和实测，下载完整 SV、日志和 Markdown，或将这次结果添加到周作品。

[四题说明](labs/methods/README.md)包括方法的输入范围、反例及复现命令。网页接受每题指定的 SV 方法语句，不能执行任意用户文件。归档可离线查看，只有实际提交并全部通过才登记完成。学习备份保存草稿和进度，仿真档案另行下载。

## 第一次自己安排输入

打开[激励设计](http://127.0.0.1:38180/#/stimulus/drive-pattern)，展开“新手引导”，先按示例运行一次。把第 6 拍点成 1，再跑一遍。点击 A、B 两行的首个差异，核对信号和时刻。自己找一组能查出三个错误的输入，再看删拍后能否复现。下载 JSON、VCD 和实验报告，也可以直接加入本周作品。[复跑说明](labs/stimulus/README.md)列出了每题的信号、起点与采样时刻。学习备份保留输入和分析，波形需单独下载或重跑。

## 第一次自己写 SV 检查条件

在[握手题](http://127.0.0.1:38180/#/workshop/fire)点“编译并验证”，先找到复位期间不应记账的那一行。修改表达式再运行，核对每一组输入。可以在“完整测试台”里查看学员代码和独立期望值，下载同一份 .sv 文件复跑。每次完成仿真后保留最近的表达式和反例，改草稿时会提示仍需验证。详见[语法、测试范围与复现命令](labs/workshop/README.md)。学习备份可恢复草稿和进度，不包含工坊仿真输出。

## 用回归结果做一次验证评审

1. 在[项目回归](http://127.0.0.1:38180/#/runs)选择“快速自检”，先预测正常组和注错组的结果，再点“开始本机回归”。运行期间可以继续上课。“当前项完成后停止”会保留当前任务的检查结果，后面的任务标为未执行。
2. 从[运行记录](http://127.0.0.1:38180/#/runs/history)点开每一项，核对工具、固定提交、复现命令和输出摘要。用“导出报告”保存 Markdown。只有本浏览器发起且版本吻合的正常组通过，才记录本机重跑成绩。还要通过项目自测。
3. 打开[覆盖率收敛](http://127.0.0.1:38180/#/runs/closure)。从 34 笔已通过的总线交易里找出 4 个空格，选择候选交易。先用预演判断是否重复，再实际重跑 UVM 基线与定向补测。选择格子可检查计数所对应的交易。用[第 9 周作品](http://127.0.0.1:38180/#/weeks/9)解释这张表还缺少哪些检查。

本机服务按端口将最近 20 个批次保存在 `.runs/<端口>/batches.json`，含结果摘要和桥接采样，同一个服务的访问者可见。浏览器里的学习备份不包含这些报告。关闭服务会中断批次。服务重启后可选中项目回归中未通过的任务重新安排。

## 本地环境

- 页面服务使用 Python 3.10+ 标准库，页面资源无运行时 CDN，使用现代 Chrome 或 Edge。关闭运行服务的控制台会停止服务。重新使用启动脚本即可恢复访问。
- 本机已装 Vivado 2023.2。使用 XSim 的实验需要在 PATH 中找到 xvlog、xvhdl、xelab、xsim。运行脚本只对其子进程补充必要环境。91 节精读课使用 [Accellera UVM 2020.3.1](content/uvm/README.md)，五个 UVM 工程使用 XSim 预编译 UVM 1.2。
- [UVM 组装教学台](labs/firstuvm/README.md)使用 XSim UVM 1.2。执行 `python labs/firstuvm/run.py all` 可运行全部四组。每次只运行固定教学台，选择题的文本不会提交给仿真器。
- [单端口 RAM](labs/memuvm/README.md)运行在 WSL Ubuntu-20.04，依次准备 newrtl、信用桥所用缓存，再执行 `python labs/memuvm/runtime.py` 验证独立的 UVM 和 ripgrep 包。
- [MESI 权限验证](labs/mesi/README.md)使用 WSL Ubuntu-20.04。顺序准备 newrtl 工具缓存、`python labs/apbtimer/extras.py` 和 `python labs/mesi/runtime.py`。正常任务包含形式证明、可达性检查和独立 RTL 仿真。
- [跨时钟四相握手](labs/cdcbus/README.md)使用 newrtl 的 Icarus 12.0、APB4 的 Verilator 5.048 和 GNU Make。实测覆盖数字功能，不能据此估计物理亚稳态概率。
- [信用桥](labs/credit/README.md)还需准备 Verilator 5.052 与适配的 UVM 2020.3.2。先配好下面的 APB4 缓存，再执行 `python labs/credit/runtime.py`。完整回归另用 `python labs/credit/run.py credit --full`。
- [APB4 寄存器组](labs/apbscore/README.md)实跑使用 WSL Ubuntu-20.04、Verilator 5.048、Z3 4.13.3 与 GCC 10。重跑前依次执行 `python labs/nmea/runtime.py` 和 `python labs/apbscore/runtime.py` 准备本地缓存。缓存文件不在学习包内。
- [自动售货机](labs/vending/README.md)复用 WSL 中的 Icarus 12.0、GNU Make。投币、找零、库存按数字模型验收，按实验规格，超出 16 位上限的金额没有另行退回。
- [写回式缓存](labs/cachewb/README.md)需要 WSL 中的 Icarus 12.0、Verilator 5.020 和 Yosys 0.52，复用 newrtl、nmea、apbtimer 的工具缓存。原版及平台实测的静态诊断和解释见项目说明。
- [曼彻斯特链路](labs/manchester/README.md)的正常与注错复跑使用 WSL、Icarus 12、Python 3、GNU Make 和 Node.js 20。C/MEX 与 MATLAB 联测不在课堂范围。
- [UART 三点采样](labs/uartvote/README.md)需要 WSL 中的 Icarus 12.0 和 Verilator 5.020，复用下述两套缓存。工厂三组实验使用 XSim 预编译 UVM 1.2。
- [同步 FIFO](labs/syncfifo/README.md)使用 WSL 下的 Icarus 12.0 和 Verilator 5.020。复用 newrtl 和 nmea 两套缓存。课堂的覆盖组实验在 Windows 下直接使用 XSim。
- [电源域控制器](labs/power/README.md)复用下方三套 WSL 环境，依次准备 newrtl、apbtimer 和 nmea 的工具。项目页可直接复盘已归档的上游与独立检查。
- [游程压缩器](labs/rle/README.md)默认运行仿真和综合。首次复跑需在 WSL 下执行 `bash labs/newrtl/setup.sh` 并在平台根目录运行 `python labs/apbtimer/extras.py` 准备 Icarus 12.0、Yosys 0.52 与依赖。故障组只需要 Icarus。
- [APB 定时器](labs/apbtimer/README.md)使用 WSL 下的 Icarus 12.0、Python 和 GNU Make，复用 `bash labs/newrtl/setup.sh`。额外的综合检查可按项目说明准备 Yosys 工具包。压缩包不包含这些工具或安装缓存。
- [NMEA 工程](labs/nmea/README.md)和[双路包路由器](labs/router2/README.md)在 WSL Ubuntu-20.04 中临时加载 Verilator 5.020、GCC 10.5。新目录首次复跑前执行 `python labs/nmea/runtime.py` 下载并校验六个工具包。这里不更换系统编译器。仅阅读课程和查看原始记录无需准备这些工具。
- 联合仿真使用 Windows 上的 WSL2 Ubuntu-20.04。当前工作区已经部署。复制到新电脑后，按 [RTL 环境说明](labs/rtl/README.md) 在发行版内执行 `bash labs/rtl/setup.sh` 和 `bash labs/bonus/setup.sh`。Icarus、MyHDL、cocotb 均安装或解压在项目的独立环境中。PWM、双口 RAM、轮询仲裁器、序列检测器、激励设计与检查器工坊复用 bonus 的 Icarus 11.0。序列检测器还需要 rtl 的 cocotb 1.9.2。仲裁器还需要 GNU Make。交通灯、AXI4-Stream、AXI4-Lite 外设、矩阵阵列和单周期 CPU 需要执行 [bash labs/newrtl/setup.sh](labs/newrtl/README.md)，使用独立的 Icarus 12.0 和 cocotb 2.0.1。交通灯普通仿真只需该 Icarus，可选的重绘流程见[波形说明](labs/traffic/README.md)。AXI4-Stream 复用 newrtl 的 Icarus、Python 3.11.13 和 GNU Make。AXI4-Lite 的仿真只需该 Icarus 和 GNU Make，可选的 lint 与结构检查见[外设说明](labs/axigpio/README.md)。CPU 再执行 [bash labs/compute/setup.sh](labs/compute/README.md)，安装本地 Verilator 用于静态检查。除法器复用 rtl、newrtl、compute 的工具链，细节见[除法器运行说明](labs/divider/README.md)。压缩包不含外部仿真工具及其安装缓存，首装需要网络。
- 仿真接口可运行预置案例，波形实验可输入两个 12 位二值串。激励设计只接受各题定义的 1–12 拍整数输入。工坊仅接受题目内的信号、指定常量、运算符和括号，由服务生成固定结构的检查程序。一次运行一个仿真任务。源码显示来自课程索引的本地文件。不要将这个本机开发服务器转发到公网。

## 实测边界

| 方向 | 入口和记录 | 实际检查 |
| --- | --- | --- |
| SECDED | [存储器](labs/secded/README.md)与[回写控制器](research/round25/scrub/README.md) | 1 个上游自检和通用综合。外接课堂控制器只保留一个维护请求，业务写经过同一仲裁器。 |
| SV 类句柄与 UVM 订阅者 | [类参数](research/round24/handles/README.md)、[广播](labs/broadcast/README.md)与[字段迁移](research/round24/flagbridge.md) | 两种模拟器分别观察任务返回前后。同一分析端口有两个直接订阅者，另有 5 种字段宏构建。 |
| VGA | [像素与同步信号](labs/vga/README.md) | 上游 1 个测试内生成 8 幅图。验证数字时序与像素，不涉及显示器。 |
| 游程压缩器 | [帧边界与解压对账](labs/rle/README.md) | 1 项上游自检加 4 项独立检查，解压 1,401 帧。通用逻辑综合和注错组单列。 |
| 双路包路由器 | [复跑范围与覆盖](labs/router2/README.md) | 上游本地目标 6 个种子，另加控制组合、压力与复位、12 拍回放。未部署 Kubernetes。 |
| APB 定时器 | [测试、波形与综合](labs/apbtimer/README.md) | 上游 669 次总线传输按一套回归计。另查运行中改周期、计数边界、字节写与中断、读响应停顿。综合不计入仿真数。 |
| 井字棋控制器 | [测试范围与九个故障](labs/ttt/README.md) | 4 个 UVM 用例、1 组纯 SV 自检及 1 个独立探针。上游的 SPEC.md 为空，判据来自 RTL 注释、测试台和独立模型。一个注错组的覆盖口径相差一格，正常组均一致。 |
| NMEA 与 FIFO | [19 份覆盖报告和 26 拍检查](labs/nmea/README.md) | 两项上游测试加 8 个补充种子和独立探针。上游原始八轮统计重复，未重复计分。关闭注错的反例单独列出。 |
| ALU 签核实训 | [六组 XSim 证据](labs/signoff/README.md) | 复用 ALU 的引脚、接口和监视器，刻意加入五个负例。逐笔核对 45 个结果和 44 次比较。 |
| SPI 主机 | [工程](labs/sv/index.json) · [日志](labs/sv/spi/run.log) | 两套 SV、两套 VHDL 测试及 4 种模式各 256 帧。VHDL 临时副本把用 failure 表示结束的无条件语句改为正常结束。 |
| ALU、总线桥、异步 FIFO、SPI/GPIO | [UVM 工程说明](labs/uvm/README.md) | 包含引脚侧检查。XSim 的 randc 限制及忽略 4 个 cover property 的情况见说明。FIFO 有独立事件计数。ALU 补正 fatal 参数，SPI/GPIO 教学副本增强检查。 |
| UART、Wishbone、I²C、LFSR | [联合仿真实测](labs/rtl/README.md) | 正常回归覆盖 97 个入口，含 4 个纯模型测试。UART 加强字节比对，I²C 在临时副本标注未用端口零常量位宽，Wishbone 增强多路复用器检查。 |
| CORDIC | [源码版本](labs/bonus/source.json) · [日志](labs/bonus/logs/cordic.log) | 3 个上游用例各跑 3 个种子，另有 2 个定向测试。临时兼容时钟参数和测试入口。 |
| PWM | [完整实验说明](labs/basics/README.md) | 上游 8 项与逐拍位置、4 位全档切换、同步复位 3 项补充检查。注错仍通过上游计数，独立探针捕获相移。仅验证 RTL 功能。 |
| 矩阵阵列教学修订版 | [修订说明](labs/newrtl/README.md) · [原版行为](labs/newrtl/logs/systolic.upstream.log) | 上游原始版本的两个负半单位偏离规格。保留原始代码，仅在临时教学副本分别修正 RTL 和参考模型。修订版通过 6 项上游测试和 2 项新增 SV 测试，原版单独用于复现偏差。 |
| 四抽头 FIR 教学修订版 | [滤波器实测](labs/fir4/README.md) · [两版按键自检](research/round30/fir-board/README.md) | 原始核心三项任务。附带课堂中断与恢复、ROM 核验和板级仿真。原版按键外壳仅供比较，数字检查之外未在实板验证。 |
| 双口 RAM | [正常与注错对照](labs/peripheral/README.md) | 上游自检和两个参数实例共 3 项。后两项遍历 640 组地址与使能组合。上游自检放过的地址混叠被补充检查发现。 |
| RV32I 单周期 CPU 教学修订版 | [复位修订与复现](labs/compute/README.md) | 原版在复位期间可误写 RAM。临时修订版通过 12 项上游测试及 3 项独立测试，含手写机器码检查。只验证已实现的对齐访存与指令子集。 |
| 桥接补测 | [场景与日志](labs/closure/README.md) | 7 组正常与注错对照。UVM 基线命中 8/12 格，最少 4 笔独立 SV 激励可补齐。只统计方向、错误响应和等待拍数区间的交叉覆盖。 |
| 轮询仲裁器 | [互斥与公平性](labs/arbitration/README.md) | 上游 15 个配置与 3 个独立检查。固定优先级饥饿负例、8 个运行器测试单列。公平性只在持续请求且接收有进展的前提下检查。 |
| 无符号除法器 | [原版、适配与边界](labs/divider/README.md) | 完整上游自检、三个位宽独立穷举、忙时干扰、异步复位。原始 RTL 和教学版均完成 6 项功能测试。未测试除数为零。 |
| 交通灯控制器 | [从复位起点到全红间隔](labs/traffic/README.md) | 一组上游自检和五组独立探针。覆盖 80 个复位位置，原始脚本也已输出 VCD 和 PNG。保留无延时 RTL 缺少显式时间单位的上游警告。 |
| AXI4-Stream 模块集 | [双包边界与实测](labs/axiswide/README.md) | 上游 9 组、1,255 项测试，加 4 项独立检查。包含位宽转换、FIFO、仲裁等。只在原工程声明的输入范围检查，未验证可选的物理实现指标。 |
| UVM 记分板实训 | [方法与判分](labs/scorecode/README.md) · [从零搭建的迁移练习](research/round17/transfer.md) | 4 个单题和 1 次四段合跑。每项各有带错示例与正确参考。逐拍参考队列由实测输入重建。 |
| UVM 对象与方法 | [对象快照](labs/objects/README.md) · [方法工坊](labs/methods/README.md) | XSim 的 UVM 1.2 库检查嵌套句柄、创建和比较策略。四道编程题共 32 个检查点，单独计分。 |
| 序列检测器教学测试台修订版 | [四种电路和误报复盘](labs/sequence/README.md) | 原 RTL 保留。原测试台对 3 种电路误报。修订测试台的 4 组 cocotb 及独立穷举 4 组通过，逐位观察 40,960 次。 |
| AXI4-Lite 外设 | [原始测试与探针](labs/axigpio/README.md) | 9 组上游场景含 856 项检查，3 组独立检查覆盖字节使能与到达顺序、复位与地址范围、中断优先级。未重复计入静态检查和波形生成。 |
| APB4 寄存器组 | [实跑与版本限制](labs/apbscore/README.md) | 50 次正常回归，10 次上游预期故障对照和独立读写探针。31 个功能桶由项目代码计数。两态仿真。 |
| APB3 与 SRAM | [定向测试与完整回归](labs/apbsram/README.md) · [试学核对](research/round28/apbsram.md) | 默认自检两项。另有 200 个种子、22 个独立变体、课堂 48 拍原版与注错轨迹。固定提交是 SV 测试台。 |
| SPI 寄存器从机 | [重跑与边界](labs/spislave/README.md) · [构建记录](research/round27/spi-impl/README.md) | 一套原版顶层测试，含 144 项检查。另核对 7,303 帧、845 拍正常与故障回放。 |
| UVM 逐位检查 | [实验](labs/bashlab/README.md) · [操作与日志](research/round27/bash-review.md) | 复用 APB I²S 的 IRQ_EN。XSim UVM 1.2 执行五组共 100 笔 APB，精读版为 Accellera 2020.3.1。 |
| 红外遥控发送 | [NEC 复跑](labs/nec/README.md) · [筛选](research/round26/nec-review.md) | 原生 4 个自检。两种波形格式和额外 432,054 次采样独立核对。 |
| APB4 与 I²S | [原生回归](labs/apbi2s/README.md) · [筛选](research/round26/i2s-review.md) | 课堂只计两个原生测试。13 种配置的完整扫描和覆盖率另列，保留未命中与不适用明细。 |
| MESI 权限 | [证明边界](labs/mesi/README.md) · [项目复核](research/round20/mesi-review.md) | 原版 2 个归纳证明任务、2 个覆盖任务。另核对 36 个前件以及 177 个状态与输入组合。模型只检查单行权限。 |
| 四相握手与异步 FIFO | [两套工具](labs/cdcbus/README.md) · [项目复核](research/round19/cdcbus-review.md) | 12 次定向正常运行。另有 44 组握手、48 组 Gray FIFO、280 次重复验证、57 ns 放行故障。 |
| 跨域进程同步 | [三组对照实验](labs/barrierlab/README.md) | 通过 XSim UVM 1.2 观察等待者计数、第二轮复用和复位唤醒。 |
| 信用桥 | [版本与复现](labs/credit/README.md) · [审查](research/round18/credit-review.md) | 项目计入 14 次定向运行。另有 19 份 UVM 正例、两类各 5 个变异，以及独立的逐拍压力测试。 |
| UVM 分析端口 | [三对实验](labs/taplab/README.md) | 追踪连接、回调顺序和复位后的未结记录。 |
| SPI 打包与解包 | [引脚对照](labs/packlab/README.md) | 3 对 XSim UVM 1.2 记录。另有[新版兼容性检查](research/round16/pack.md)，新版源码推导不计入实测。 |
| 自动售货机 | [固定版本、56 个上游检查和独立探针](labs/vending/README.md) | 6 段上游测试加 6 组独立探针。比较 16 件商品和 128 笔记录，正常 26 拍，注错 23 拍。 |
| 调查一批异常 | [回归分诊](labs/triage/README.md) | 7 条任务和 9 段复核记录。6 条来自教学夹具，另 1 条核对 SPI 注错。自动判证据、数值与处置，交接文字自评。 |
| UVM 序列锁 | [序列器与锁](labs/locklab/README.md) | 3 组正常与注错实验。另保留[没有完成读回的探索](research/round15/lock.md)，仅供研究版本差异。 |
| 写回式缓存 | [固定版本、诊断与验证边界](labs/cachewb/README.md) | 4 组上游配置、12 组额外几何参数和 16 组字节使能。仅限列出的参数、32 位对齐请求与单笔在途。 |
| UVM 部分写预测 | [字节使能、字段和通知](labs/bytelab/README.md) | 3 对 XSim 记录。将单地址 16 位教学模块的真实值对照预测器镜像与发布次数。 |
| 曼彻斯特数字链路 | [固定版本与实验范围](labs/manchester/README.md) | 两个原始入口运行同一套回归，合计按五档翻转率、4,096 位序列和 4 组独立检查计 10 项。数字仿真不包含物理信道。 |
| UVM 排空 | [异议释放与父子传播](labs/drainlab/README.md) | 3 对正常与故障实验。将排空时间设置到空闲组件、漏掉父层等待、错误地只在父层重新申请，都会使末笔没有比较。 |
| UART 接收器 | [固定源码和实测矩阵](labs/uartvote/README.md) | 5 组上游配置和 4 组独立检查，含 320 组采样组合。数字仿真不模拟真实亚稳态。 |
| UVM 工厂 | [三路计算对照](labs/factorylab/README.md) | 3 对正常和注错仿真，验证类型替换、实例路径和登记顺序。计入课堂实验。 |
| 同步 FIFO | [上游及独立复验](labs/syncfifo/README.md) | 上游 10 组自检、4 种变异、静态检查与额外 4 组功能验证。独立验证限于 8 位、深度 2、4、16。 |
| 功能覆盖 | [四次覆盖评审](labs/bins/README.md) | 两道 FIFO 题仿真项目 RTL。两道桥接题在 XSim 中重放已采样的交易，单独验证覆盖组。 |
| UVM 事务队列 | [三组双轨记录](labs/tlmlab/README.md) | 查看与取走、可变句柄和队满拒收。 |
| 电源域控制器 | [上游测试和四项补充检查](labs/power/README.md) | 临界应答、控制组合、沿间控制、并发断言与通用综合。未验证物理电源行为。 |
| SVA 编程 | [四道题](labs/properties/README.md) | 原版与注错版各仿真一次，另逐项检查触发位置、采样时机与布尔条件。 |
| UVM 事件 | [三组记录](labs/eventlab/README.md) | 时间片、最近一次数据、事件复位。读取数据的行为要标明库版本。 |
| 约束练习 | [四题的计划和证据](labs/constraints/README.md) | 逐输入核对约束表达式。在 XSim 上随机化，再定向补测。 |
| UVM 随机化 | [三组对照日志](labs/randomlab/README.md) | 对照求解返回、驱动取件与引脚采样，区分忽略失败与求解后改写。 |
| 激励设计 | [四路仿真和删拍](labs/stimulus/README.md) | 每题预设 3 个故障变体。逐拍核对原版、变体、外部预测与 VCD。仅统计这些指定故障。 |
| UVM 序列与响应 | [三组实测](labs/seqflow/README.md) | 三组课堂程序分别复现仲裁错误、提前通知完成、取错响应。 |
| 检查器工坊 | [编程题](labs/workshop/README.md) | 6 道表达式题使用独立真值核对。导出的测试台已用 Icarus、XSim 对照复跑起始代码与参考答案。 |
| UVM 报告机制 | [实测](labs/reporting/README.md) | 3 组正常与负例共用各自的编译快照，检查消息详细程度、报告动作、降级和截获。 |
| 断言和计分板 | [SVA](labs/assertions/README.md) · [乱序实验](labs/reorder/README.md) | 4 个正常与注错对照实验，6 条独立的单方向、单拍响应序列。多 ID 实验不对应站内的单笔 AXI4-Lite 桥接工程。 |
| UVM 复位预测 | [实验说明](labs/ralreset/README.md) | 3 组使用 XSim 预编译 UVM 1.2 的正常与负例。前两题只使用模型，最后一题用自定义后门读 RTL 寄存器。 |
| SV 小实验 | [运行说明](labs/exercises/README.md) | 此目录有 42 项预测实验，含两项 [FIR 定点数](labs/exercises/FIR.md)和两项 [SPI 引脚与四态判读](labs/exercises/MISO.md)。普通课文中的代码片段用于讲解，带环境上下文，不能全部单独编译。 |

实测通过只表示记录的版本、仿真器、配置与用例符合检查条件。没有把上板验证、模拟电气行为、物理亚稳态、未测参数或任何形式的全设计零缺陷证明算入成果。测试入口数不等于功能覆盖率，刻意注入的失败样本单列。

## 第 30 轮复核

- [第一行表达式](research/round30/fire/README.md)可从第一个小作品的末步选学。第 4 组仍在复位。8 组输入独立推演，编译仿真成绩另计。浏览器覆盖全部 256 种三输入布尔函数的代表写法，逐行比对 Icarus 11.0。[仿真记录](research/acceptance/v30-vectors.log) · [三屏试读](research/acceptance/v30-preview.log)
- 第 4 周先学[四格历史](http://127.0.0.1:38180/#/lesson/fir4-window)，再读[负数取整](http://127.0.0.1:38180/#/lesson/sv-fir-floor)和[外接饱和](http://127.0.0.1:38180/#/lesson/sv-fir-rails)。遇到[下游停顿](http://127.0.0.1:38180/#/lesson/fir4-stall)，核对输入成交、输出首次有效与下游取走三处原始行号。[三项回归与故障实测](research/acceptance/v30-fir4-live.log) · [全量流程](research/acceptance/v30-fir4-full.log) · [定点实测](labs/exercises/FIR.md)
- [按键课](http://127.0.0.1:38180/#/lesson/fir4-button)用日志核对 4 个中断位置和沿间短脉冲。Basys 3 教学修订版要求持续 100 MHz 时钟，按键远离有效沿改变，保持至少三个上升沿。测试范围只包含数字仿真与实现报告。上游原始外壳的 52 个异步控制风险端点保留作[对照](research/round30/fir-board/README.md)，两版不等价，未在实板测试。
- 第 7 周[回归交接](http://127.0.0.1:38180/#/lesson/job-fir-signoff)对照[四份 XSim 记录](labs/exercises/controls/README.md)。收到两份删节材料时，先写缺哪些行，再看原文。每份删节都取自已记录的同一次运行。
- [GitHub 定向检索](research/round30/uvmscout-search.json)按仓库名去重后新增 247 个候选。本轮新增项目来自上轮暂缓收录的 FIR。它的独立修订经过另一次实现和复跑。

## 第 29 轮复核

- 第 1 周在 [SPI 回环练习](http://127.0.0.1:38180/#/lesson/spi-echo)点击第 7 位翻转，再输入两位十六进制预测。对应 1,024 帧真实 XSim 记录。打印错误练习使用另外两次原测试台仿真，保留波形及端口重建。两类实验都不增加项目数。[运行说明](research/round29/spi-byte/README.md) · [复跑](research/acceptance/v29-spi-byte-live.log) · [网页检查](research/acceptance/v29-spi-byte-ui.log)
- 选择项目文件后进入排错，点“进入项目复现”能返回同一文件。小作品里答错项目题后，从错题页订正可以回到原步骤。精确搜索唯一文件名也会定位到文件。[试学](research/round29/learner.md) · [复查记录](research/acceptance/v29-project-return.log)
- 第 11 周 [UVM 显式预测](labs/predlab/README.md)使用第 9 周 APB3 与 SRAM 的原件。五组各十次总线访问，三组出现模型误报，一组静默错配。[实跑](research/acceptance/v29-pred-live.log) · [逐行复核](research/round29/pred-evidence.md) · [交互检查](research/acceptance/v29-pred-ui.log)
- 同时打开多个页面时，课程目录可以共享核验结果，浏览器可复用本机 HTTP 连接。模拟器仍按原有规则串行运行。[启动时间与范围](research/round29/loading/cold-start.md) · [目录更新测试](research/acceptance/v29-catalog.log)
- 本轮另有一份数字验证通过的四抽头 FIR 候选。附加的 Vivado 实现检查提示板上自检电路有 RAM 异步控制风险，暂不计入课程和项目。[筛选与实测记录](research/round29/fir4-review.md)

## 第 28 轮复核

- 第 3 周把 [MISO 撤选与交接](labs/exercises/MISO.md)拆成逐点判读和整段预测。浏览器里选一处采样，先转换数值，再判断检查器是否报警。原件经 XSim 2023.2 复跑，第二路由测试台模拟，未测电气特性。[仿真](research/acceptance/v28-miso.log) · [触屏与键盘检查](research/acceptance/v28-miso-ui.log)
- 第 7 周从[缺陷单写作课](http://127.0.0.1:38180/#/lesson/job-ticket)进入 ALU 和桥接案例。先存入作品，改动草稿后再追加。作品上方可选中早期版本并返回案例。桥接的地址和交易号来自正常日志，1,365 ns 的失败时间来自注错日志。[试学记录](research/round28/learner.md) · [三屏复查](research/acceptance/v28-ticket-path.log)
- 第 9 周的 [APB3 与 SRAM](labs/apbsram/README.md)用 `python -B tests/regression.py apbsram` 复跑原版和教学故障。第 36 拍内部存储字被破坏，第 38 拍仍读对，到第 47 拍才在总线上读错。完整回归另用 `python -B labs/apbsram/extended.py all`。种子事件和变体错值可在浏览器逐项查看。[实跑](research/acceptance/v28-apbsram.log) · [七份全量回归对照](research/acceptance/v28-apbsram-extended.log) · [工作台](research/acceptance/v28-apbsram-ui.log) · [检索筛选](research/round28/apbsram-review.md)

## 第 27 轮复核

- 第一课新增 [64 拍 XSim 对照](research/round27/edge/README.md)。点 D 切换输入，点拍号选位置，读同一上升沿、#0 和 1 ns 后的三个样本。只在展开时读取实测记录。浏览器中改动 D 不会触发仿真或记为答题通过。[重新仿真](research/acceptance/v27-edge-live.log) · [网页对照](research/acceptance/v27-edge-scope-ui.log)
- [日程与断点](research/round27/resume-learner.md)同时保存当前任务、阅读位置和四拍练习的输入与光标。补读可以直接回到原课，切换浏览器时用本地学员里的 JSON 导出与导入。本机已有的手动调整或还原优先。[修复前](research/round27/resume-before.log) · [五组复核](research/acceptance/v27-flow-resume-ui.log) · [备份合并](research/acceptance/v27-edge-backup-ui.log)
- 第 3 周 [SPI 从机](http://127.0.0.1:38180/#/project/spislave)用 `python -B tests/regression.py spislave` 重跑正常和故障组。第 270 拍的错误写使能早于第 271 拍的寄存器变化。另有 GTKWave 加载和 Vivado 构建记录，外部板级时序及实物通信没有验证。[实跑](research/acceptance/v27-spislave-live.log) · [波形工具](research/acceptance/v27-spi-wave.log) · [回放](research/acceptance/v27-spislave-ui.log)
- 第 12 周 [IRQ_EN 位检](http://127.0.0.1:38180/#/lesson/uvm-bash-flip)用 `python -B labs/bashlab/run.py all` 复跑。五组中一组出现两次预期 UVM 错误，另两组故意让位检漏掉同一缺陷。核验脚本检查实际总线数据和定向读回。[复跑](research/acceptance/v27-bash-live.log) · [六份输入与全部记录](research/acceptance/v27-bash-scope-ui.log)
- [APB I²S 四个扩展入口的第二轮验证](research/round27/apbi2s-rerun/extended-review.md)保留两套日志的逐项对照，475 次运行分别换种子，和旧档的对应判定一致。完整扫描与两种波形导出均不重复增加项目入口数。

## 第 26 轮复核

- [NEC 红外发送器](http://127.0.0.1:38180/#/project/nec)从引脚解出两帧。独立探针测到注错前后忙信号总长相同，但地址反码在第 56,250 拍开始偏离。第三帧被复位取消。只检验固定输入条件下的数字 RTL，未验证制版网表、板卡或光学链路。[正常与故障复跑](research/acceptance/v26-nec-live.log) · [四项自检与两种导出](research/acceptance/v26-nec-all.log) · [回放验收](research/acceptance/v26-nec-ui.log)
- [APB4 到 I²S](http://127.0.0.1:38180/#/project/apbi2s)检查 25 次访问与三帧数字字。第 20 次访问在时钟第 1,065 拍，先看到中断偏差，第 21 次读回才看到状态不同。[复跑](research/acceptance/v26-apbi2s-live.log) · [交互验收](research/acceptance/v26-apbi2s-ui.log)
- [时间标签课](http://127.0.0.1:38180/#/lesson/sv-time-label)讲解原始测试台在本机的显示限制。部分日志把 100 ps 为单位的数值标成 ns。用相同种子另行复跑 162 项受影响测试，核对 2,014 条时间、地址和值。保留原始日志和校正对照。[XSim 独立实验](research/round26/time-format/README.md)
- [覆盖率评审](research/round26/branch/README.md)可从 325 份 Verilator 数据库重建第 314 行。网页逐个展示配置、测试、状态和源行，分别统计源码和实例。[验收](research/acceptance/v26-branch-ui.log)
- 在根目录运行 `python -B tests/regression.py nec apbi2s time-label` 复跑课堂默认入口。原生扩展模式需另装依赖，命令与边界见各项目说明。未将其他 IP 或综合流程列入验收范围。

## 第 25 轮复核

- 在[间隔复习](http://127.0.0.1:38180/#/study/review)中，原题和换场景题分别保存错选、订正日和待办状态。同一天同一知识点复习只计一次 3 分钟。兼容旧备份中还能读取的记录，旧版已覆盖掉的选项无法恢复。见[复现说明](research/round25/review.md)、[单元测试](research/acceptance/v25-review_pair.log)和[浏览器实测](research/acceptance/v25-pair-ui.log)。
- 第 2 周新增[串行采样](http://127.0.0.1:38180/#/lesson/sv-word-start)，第 6 周新增[符号转换](http://127.0.0.1:38180/#/lesson/sv-cast-order)。可运行 `python -B tests/regression.py serial-window shift-cast`。窗口图取自 XSim 上升沿的实测记录，滑条切换其他低字节时使用浏览器推演。复核步骤见[线路与补码](research/round25/serial.md)。
- 第 4 周的[纠错回写](http://127.0.0.1:38180/#/lesson/secded-scrub)把原存储器接到外部教学控制器，重放错误累积、同址更新、业务写冲突及异址重试。`python -B research/round25/scrub/run.py` 启动五场仿真。工具和模型范围见[实验说明](research/round25/scrub/README.md)。
- 本轮增加三节课和两道实测题。项目总数保持 39。串行短测和外接控制器均为课堂编写，未新增独立项目。

## 第 24 轮复核

- 从[第一次改一行 SV](http://127.0.0.1:38180/#/workshop/fire)开始。在只读预测页也有入口。保留原条件运行，找出漏掉的复位，再改条件。系统会指出语法失败位置或第一个反例。[试学记录](research/round24/first-code.md)和[三种宽度实测](research/acceptance/v24-first-code.log)可供复核。
- [第 4 周 SECDED](labs/secded/README.md)保留上游自检和通用综合。`python -B tests/regression.py secded` 跑正常与故障两组。16 个地址各用一个固定字，穷举每个字的零至两位翻转，共 12,496 次。未测三错或实体存储。首次准备 WSL 工具链需要联网。
- 第 5 周的[类参数课](research/round24/handles/README.md)与第 6 周的[双订阅者广播](labs/broadcast/README.md)由 `python -B tests/regression.py handle-input handle-inout broadcast-alias` 通过网站接口复跑。两道传参题使用 XSim，额外的 Verilator 独立对照按传参课说明执行。尝试[对象指向练习](http://127.0.0.1:38180/#/lesson/objects)，抓住重绑、浅拷贝和比较遗漏的区别。
- 第 11 周的[字段迁移](research/round24/flagbridge.md)对照五组构建。只测课堂对象和原中断包，没有在五种配置下重新验收整个 SPI 项目。原测试台移植时的两次编译诊断、适配项、DPI 设置和手写容差均保留在案。页面读归档，重跑使用 `python -B labs/flagbridge/run.py`。
- [本轮筛选](research/round24/secded-review.md)含 GitHub、GitLab 和 Gitee。课堂对照、故障复现和不同模拟器下的重复运行均不增加项目计数。

## 第 23 轮复核

- [VGA 工程](labs/vga/README.md)按上游指定的 Icarus Verilog 2005 模式验收。用 `python tests/regression.py vga` 跑完整上游自检和注错组。原版 1 个测试内含 8 幅图。页面缩略图有缩放，精确颜色以取色值与原始 PPM 为准。
- [行同步](labs/pulsewin/README.md)和[首像素](research/round23/startup/README.md)记录范围不同。启动短测只在本机 Icarus 12.0 的 `-g2012` 模式出现未知首格。未在实体板卡或显示器上测试。
- [虚拟序列](labs/vseqlab/README.md)使用 XSim UVM 1.2，保留异步 FIFO 的原始 RTL 与验证环境。用 `python tests/regression.py vseqlab` 复跑三对实验，项目总数不变。
- [次日续学](research/round23/journey.md)、[工厂替换](research/round23/factory.md)、[波形与首像素](research/round23/pulse.md)均有试学报告。对应脚本为 `tests/journey_ui.py`、`tests/factory_desk_ui.py` 和 `tests/pulse_ui.py`。另有 `tests/vga_ui.py` 和 `tests/vseq_ui.py` 对比图像与交易记录。

## 第 22 轮复核

- [多分区存储仲裁](labs/banks/README.md)使用 WSL Ubuntu 20.04 和 Verilator 5.052。运行 `python tests/regression.py banks` 可通过网站接口跑 15 项冒烟和故障组。完整 1,520 项、变异、波形、绘图、代码覆盖、仲裁器证明和综合使用 `python -B labs/banks/run.py banks --full`，另行复核，不叠加到项目入口数。初次准备需要联网，包内的阅读和证据核验支持离线使用。
- [地址映射](labs/bankmap/README.md)用 XSim 扫描所有 8 位字地址。对照[32 路负载](labs/bankstudy/README.md)时注意容量、客户端数和计时终点均已改变。
- [ALU 探针](labs/aluprobe/README.md)、[字段自动化](labs/fieldlab/README.md)和[中断边界](labs/irqbound/README.md)使用 XSim UVM 1.2。关于新版的源码阅读与本机旧版库的观察分开记录。
- [初学者试学](research/round22/learner.md)复核第 5 至 7 周的衔接。可运行 `python tests/banks_ui.py`、`python tests/bankmap_ui.py`、`python tests/bankstudy_ui.py`、`python tests/aluprobe_ui.py` 和 `python tests/irq_ui.py`。使用临时 Chrome 环境，不改学生记录。

## 第 21 轮复核

- 通过 `python tests/regression.py memuvm` 复跑三个正常种子及复位误写组。内部首错和端口首错来自独立短探针。原始 UVM 结果使用自己的时间轴。范围为默认 16×8 配置，首次写入前的读值没有规格保证。
- `python tests/firstuvm_api.py --live` 逐一重跑四个 XSim 场景，`python tests/assembly_progress.py --live` 从浏览器复跑过早采样组并验证导出记录。省略 `--live` 可检查归档、异常请求或进度。
- 临时 Chrome 配置下可运行 `python tests/identity_ui.py`、`python tests/assembly_ui.py`、`python tests/memuvm_ui.py`，查看[试学与修正](research/round21/learner.md)。

## 课程依据与维护

- [项目筛选记录](research/筛选记录.md)、[去重脚本](research/count.py) 和各子目录中的 LICENSE、固定提交、来源清单、适配记录与日志。保留第三方许可，页面图标使用 [Lucide](web/lucide-LICENSE.txt)。
- [Accellera 的 UVM 参考实现](https://www.accellera.org/downloads/standards/uvm) 用于源码追踪。[OpenTitan 验证方法](https://opentitan.org/book/doc/contributing/dv/methodology/index.html)、[项目检查清单](https://opentitan.org/book/doc/project_governance/checklist/index.html) 与 [Apple 验证工程师职位](https://jobs.apple.com/en-us/details/200696329-0836/design-verification-engineer) 用于设计岗位练习。岗位作品模板为本平台编写。
- [Arm AXI 规范 A5、B1](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf?hash=6325311012DDADF238C35A6C0FD734E520754F82&la=en&revision=71bd7c57-2ed7-487b-bc3e-68c4ab56fa5f#page=81)用于区分多 ID 读响应排序与 AXI4-Lite。[Accellera 断言教程](https://www.accellera.org/images/resources/videos/SystemVerilog_Assertions_Tutorial_2016.pdf#page=105)和[空成功示例](https://www.accellera.org/images/resources/videos/systemverilog-design-tutorial-2015.pdf#page=8)用于设计采样练习。
- [迭代记录](CHANGELOG.md) 记下版本、待办与复验情况。原始检索目录、工具缓存、浏览器截图及重跑产生的临时文件未纳入 Git，课程只依赖明确的本地索引与模拟器。
- 运行 `python -X utf8 tests/audit.py` 核查保存的证据与课程关联。运行 `python -X utf8 tests/regression.py` 通过临时 HTTP 服务重新调用项目和波形仿真，耗时若干分钟。可加项目 ID 来限定范围。运行 `python -X utf8 tests/regression.py sv-exercises assertions reorder ralreset closure reporting seqflow objects configlab randomlab` 复跑课堂案例。运行 `python -X utf8 -B tests/workshop.py --xsim` 交叉核对工坊真值和导出文件，`tests/workshop_ui.py` 检查网页编辑、错题、草稿与下载。避免同时从网页和终端重跑同一个项目。
- 运行 `python -X utf8 -B tests/stimulus.py --xsim` 对照 Icarus 与 XSim 的四组输出。运行 `tests/lesson_vectors.py` 独立验证 RAM 课文代码。运行 `tests/stimulus_ui.py` 检查四题的导入、撤销、仿真、删拍、下载与周作品。
- `python -X utf8 -B tests/scorecode.py --live` 核对归档，再在独立端口实跑十份记分板代码。使用 `python -X utf8 -B tests/scorecode_ui.py --port 38180 --live` 从浏览器核对草稿、报告、组间清空与跨页同步。省略 `--live` 可跳过重新编译。
- `python -X utf8 -B tests/methods.py --live` 用独立期望核对四题并实跑四种不同写法。运行 `tests/methods_ui.py` 检查交互、下载、草稿有效性与周作品。
- `python tools/plan.py` 核对测试计划的 35 段原始资料。想练进制输入、证据回跳、批改、备份和失效保护，运行 `python tests/plans_ui.py`。
- `python tests/regression.py apbscore packlab frame-tail hit-union` 复跑 APB、SPI 打包与 SV 预测实验。对应的交互检查为 `tests/apbscore_ui.py`、`tests/pack_ui.py` 和 `tests/reader_ui.py`。
- `python tests/regression.py vending locklab coin-cap bcd-read` 复验售货机、序列锁和金额换算。用 `python labs/triage/run.py` 复现分诊的 12 份课堂记录。用 `tests/vending_ui.py`、`tests/lock_ui.py`、`tests/triage_ui.py` 检查课堂交互。
- `python tests/regression.py cachewb bytelab mask-expand toggle-write` 复验缓存和部分写仿真。`tests/cachewb_ui.py`、`tests/byte_ui.py` 验证缓存与寄存器实验。
- `python tools/core.py` 检查入门作品引用的 26 个文件、49 处范围与 12 道收尾题。`python tests/core_ui.py` 实测原文定位、引用、备份和拒绝导出失效证据。
- `python tests/regression.py manchester drainlab parity-fold enable-delay` 复跑第十三轮项目和实验。`tests/manchester_ui.py` 与 `tests/drain_ui.py` 分别核对链路与排空轨迹。
- `node tests/study_engine.mjs` 读取课程接口，用 30 种配置复核日历、导入和跨日复习。`python tests/study_ui.py` 在隔离的浏览器完成时间跳转、手机续学与备份恢复。
- `python tests/regression.py uartvote factorylab uvm-alu` 跑新增实战与关联工程。`tests/uartvote_ui.py`、`tests/factory_ui.py` 检查交互与损坏记录。
- `tests/bins.py --live`、`tests/bins_ui.py --live` 复验功能覆盖和备份。`tests/syncfifo_ui.py`、`tests/tlm_ui.py` 和 `tests/lineage_ui.py` 分别检查硬件队列、事务队列和定时器跨用例对照。
- `tests/properties.py --live` 和 `tests/properties_ui.py --live` 用 XSim 复验不同断言及作品导出。`tests/event_ui.py`、`tests/power_ui.py` 和 `tests/tickets_ui.py` 核对事件、电源域和全部缺陷单。
- `tests/constraints.py --live` 检查四道约束练习的不同解法、无解与种子复现。`tests/constraints_ui.py --live` 在浏览器中实跑、定向补测、合并作品与备份。`tests/router_ui.py`、`tests/rle_ui.py` 和 `tests/random_ui.py` 检查路由器、游程压缩与 UVM 日志的逐行回放。
- `tests/first_ui.py` 在独立端口测试零基础路线与交通灯实跑。`tests/config_ui.py` 逐事件对照四份正常和四份故障记录。`tests/apbtimer_ui.py` 核对定时器逐拍回放与异常记录拒绝。
- 启动平台后可用 `tests/startup.py` 并发打开课程，`tests/seqflow_ui.py` 复查序列回放、原始行号、读取中断恢复及异常记录拒绝。
- 启动平台后运行 `python -X utf8 tests/browser.py` 检查桌面和手机布局、交互和可见内容。该检查需 Python Playwright 与本机 Chrome，不使用个人浏览器资料。运行 `python -X utf8 tests/replay.py` 可从独立的浏览器点击交通灯、PWM、矩阵阵列、断言、乱序与复位实验的仿真按钮。
- `tests/batches.py` 用模拟任务核对运行状态与参数检查。`tests/batch_stop.py` 使用临时服务实测 UVM 回归、跨页进度和停止操作。`tests/batch_ui.py` 在已启动的平台运行桥接补测、RAM 和 CPU，留下两份真实报告。
- 维护者可将要发布的文件加入 Git 暂存区，再执行 `python -X utf8 -B tools/package.py`。打包脚本从暂存快照读取课程，解压至全新目录，通过离线审计后才替换 `output/芯验学堂-本地版.zip`。
