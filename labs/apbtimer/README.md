# 从 AXI 请求追到 APB 定时器

打开[正常日志](logs/apbtimer.log)，搜索 TRACE tick=14。此时软件改写了下一轮的周期，当前 COUNT 仍要从 4 倒数到 3。对比[故障日志](logs/apbtimer.fault.log)，同一拍变成了 5。哪一行 RTL 规定写入什么时候会改变当前计数？

## 源码和范围

[上游原件](https://github.com/Nitishkumar-eng/AXI4-Lite-to-APB4-SoC-Subsystem/tree/d8a7f568b86a8aa46c794984ba4a63c55e11cc16) 由 Nitishkumar Patil 以 [MIT](vendor/apbtimer/LICENSE) 许可发布。vendor/apbtimer 下保存完整 20 个文件。初次审查与固定提交 ZIP 的内容逐文件一致。[source.json](source.json) 记录提交号、下载 URL、压缩包及文件摘要。运行时校验原件，所有编译、图形重建和故障注入仅在临时副本进行。

实验包含 AXI4-Lite 到 APB4 桥、GPIO、32 位定时器及 64 字暂存 RAM。系统为单时钟域。桥可分别缓存一笔读和一笔写。地址与写数据允许不同拍到达，读请求不必等待尚未配齐数据的独立写。对同一位置有依赖的读应等写响应完成后再发送。外设访问无突发，无 APB 超时处理。RAM 有两拍等待，复位不清空 RAM，使用前须先初始化。这里的定时器寄存器行为属于该设计，不能直接套到其他外设。

| 地址 | 寄存器 | 行为 |
|---|---|---|
| 0x40001000 | RELOAD | 下次装载值，支持字节写。值 0 的中断间隔按 1 拍处理 |
| 0x40001004 | COUNT | 当前剩余计数，只读，写入返回 SLVERR |
| 0x40001008 | CTRL | 位 0 运行，位 1 周期，位 2 中断使能。低字节写入使计数重启或停止，优先于当拍倒数 |
| 0x4000100C | STATUS | 位 0 为 pending，写 1 清除。到期与清除同拍时，到期优先 |

## 如何复跑

在平台根目录打开 PowerShell。离线审计只依赖 Python 3.8 或更高版本。运行仿真需要 WSL 的 Ubuntu-20.04 x86_64 或相同条件的 Linux，具备 Python 3、GNU Make、Icarus 12.0。与站内其他实验共用只读的 labs/newrtl/.runtime/icarus。初次从源码部署时，先按[运行环境说明](../newrtl/README.md)配置。现成工作区已有该目录时跳过安装。

~~~powershell
wsl.exe -d Ubuntu-20.04 -e bash labs/newrtl/setup.sh
~~~

~~~powershell
python labs/apbtimer/audit.py
python labs/apbtimer/run.py apbtimer
python labs/apbtimer/run.py apbtimer --fault
~~~

完整 CI 复跑还执行两次逻辑综合。可选的 extras.py 使用 HTTPS 获取 [8 个固定的 Debian trixie amd64 包](packages.json)，由文件大小与 SHA-256 双重校验，保存在 .runs/packages。离线可将已验证的缓存原名放入该目录。综合脚本使用 dpkg-deb 在新的 Linux 临时目录解压，指定私有加载器调用 Yosys 与 ABC，无需管理员权限或安装系统包。

~~~powershell
python labs/apbtimer/extras.py
python labs/apbtimer/run.py apbtimer --all
~~~

复跑写入 .runs/apbtimer.log、.runs/apbtimer.fault.log 或 .runs/apbtimer.all.log。教学证据留在 logs，不会被刷新。归档于 2026-12-30（UTC+8），日志使用 UTC。常规仿真打印 PASS apbtimer，指定故障确被检出时打印 DETECTED apbtimer。其他报错、中断、告警或不完整输出不能代替成功判词。

## 上游原样流程

按[上游 CI](vendor/apbtimer/.github/workflows/verify.yml) 的命令执行 make figures 和 make synth xc7。实际宿主是 WSL Ubuntu 20.04，Icarus 12.0，Python 3，综合调用与其 CI 匹配的 Debian Yosys 0.52-2。没有改变 RTL、测试台、随机种子、Makefile 或波形生成脚本。

- 上游 [tb.sv](vendor/apbtimer/tb/tb.sv) 有一个完整的自检入口。含不同步到达的写地址和数据、读写并发、响应暂停、外设操作、错误地址、RAM 按字节合并、复位中止写及读回。种子 9321。正常完成 337 写、332 读，APB 传输 669 次，等待 1294 拍。仿真结束于 73820 ns。
- 平台在 make figures 之前移走临时副本中已有的 6 张输出 SVG，要求测试台生成新的 VCD，再由原始脚本从该 VCD 重建全部 6 张 SVG。每张摘要与上游原件相同。VCD 文件包含运行日期，所以独立运行的 VCD 摘要可能不同。临时大文件不随包保存。
- [checks.py](checks.py) 另从 VCD 中提取 DUT 的实际信号，在 7382 个时钟上升沿重数握手。AW 和 W 各 338 次，B 仅 337 次，其中一笔等待中的 RAM 写被复位中断。AR、R 各 332 次。完整 RAM 写覆盖全部 16 种字节掩码。每种掩码在随机循环各有 16 次，另外 64 笔初始化写和 2 笔示例写也纳入核对。
- [完整复跑日志](logs/apbtimer.all.log) 保存通用综合和 Xilinx 7 系列综合的最终检查与统计段，以及 JSON 网表摘要。两项结构检查均为 0 个问题。通用映射 5784 个单元，XC7 映射 1205 个单元。单元数量受工具版本和映射策略影响，上游 docs 中的 0.71 统计另行保留。没有执行布局布线、时序签核或硬件测试。

## 另加四项自检

| 项目 | 实际检查 |
|---|---|
| timeline | 31 拍追踪 5 次 AXI 写，检查地址、字节掩码、APB 两阶段、写响应、倒计时和中断。以第 17、22、27 拍为独立到期基准 |
| lanes | RELOAD 写掩码 0101 得到 0x11BB33DD。验证写只读 COUNT 报错，中断屏蔽时 pending 仍置位以及写一清除的条件 |
| sweep | 单次与周期两种模式，每种 RELOAD 从 0 到 17，合计 36 组，逐拍比较首次中断延迟，再读回 CTRL 和 STATUS |
| snapshot | 计数从 12 启动，读请求在当前值为 8 时采样。读响应多停 10 拍仍须保留 8，现场计数已归零且中断有效 |

后三项仅从 AXI 端口和 IRQ 验证，不依赖内部计数寄存器。通过数按上游 1 套加 4 项计为 5。额外的完整 CI 复跑、综合和故障检出均不重复计数。

## 逐拍判读与故障

[timeline.sv](timeline.sv) 在下降沿驱动，下一上升沿先采样握手，延后 1 ns 再观察非阻塞赋值结果。aw、w、b 表示 AXI 各自真实握手，sel、en、ready、wr 对应 APB 选择、访问、就绪和写方向。无效时地址、数据和选通显示为 0。箭头两端是同一上升沿更新前后的值。

| tick | 发生的事 |
|---|---|
| 1 → 4 | AXI 接受 RELOAD=8，APB 于第 4 拍写入 |
| 6 → 9 | 控制字 7 让计数器从 8 启动，第一次应在第 17 拍到期 |
| 11 → 13 → 14 → 15 | 接受 RELOAD=5，进入 APB 准备阶段，完成写入，最后返回写响应。正常第 14 拍 COUNT 从 4 减为 3 |
| 17 | 到期装入新周期 5，pending 与 irq 升高 |
| 19 → 22 | 清除与再次到期同拍，pending 与 irq 都保持 1 |
| 25 → 27 → 28 | 再发清除，第 27 拍到期但 APB 尚在准备，下一拍写入成功，pending 与 irq 清零 |

故障运行只在临时 [soc_top.sv](vendor/apbtimer/rtl/soc_top.sv#L96) 的运行分支插入错误逻辑，让成功写 RELOAD 时立即用写数据覆盖 COUNT。前 14 个采样点 tick=0～13 必须和原件完全相同。第 14 拍同一请求已完成，实际 COUNT 变为 5 而预期是 3。检查器立刻中止。负例要求 Icarus 退出 1、指定的 COUNT_MISMATCH 和终止时间一致，之后没有故障实测数据。
