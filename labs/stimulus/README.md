# 第一次设计能抓到错误的激励

打开 [连续四个 1](http://127.0.0.1:38180/#/stimulus/drive-pattern)，展开“新手引导”。先跑示例，点波形第 4 列。数一下从开头到这一列有几个连续的 1。原版为 0，A 已经变为 1。再把第 6 拍点成 1，运行前先预测有哪些输出会改变。

完成条件是在同一次提交中检出三个指定变体。改动输入不会抹掉已经获得的通过记录。旧结果与当前输入不一致时，下载报告和加入周作品都会暂停。返回任一旧结果时，先核对波形上方的说明，再读日志。

| 题目 | 输入文件每一行的字段 | 初始状态 | 采样时刻 |
| --- | --- | --- | --- |
| [连续四个 1](../sequence/README.md) | i_data | Moore 重叠型，复位后释放 | 沿后 1 ns，首拍 16 ns |
| [双口 RAM](../peripheral/README.md) | we、wa、wd、ra | 先把 8 个地址逐个写为零 | 沿后 1 ns，首拍 86 ns |
| [三路轮转](../arbitration/README.md) | req、accept | 第一次从 0 号开始找 | 沿前 1 ns，首拍 14 ns |
| [PWM](../basics/README.md) | reset、duty | 位宽 2，先同步复位并装入 0 | 沿后 1 ns，首拍 16 ns |

上述时间以仿真起点为零，行与行之间相隔 10 ns。所有信号的取值、位宽、练习版本、初始示例和提示集中在 [cases.json](cases.json)。文件只接受 1–12 行范围内的非负整数。req 在界面上按二进制掩码显示，输入文件使用十进制。网页种子 1 到 4294967295 用于 xorshift32，按行和列生成对应位宽的数。保存的输入文件可以独立于生成器重放。

## 从浏览器切换到命令行

Windows 入口使用 WSL Ubuntu-20.04。先在该发行版运行 [bash labs/bonus/setup.sh](../bonus/setup.sh) 准备 Icarus 11.0。下面的文件名以课程根目录为起点，VCD 只允许写入新文件。也可将下载的 JSON 移到别处，使用完整路径。

```powershell
python -X utf8 -B labs/stimulus/run.py --plan drive-ram.json --vcd first.vcd
python -X utf8 -B labs/stimulus/audit.py
python -X utf8 -B labs/stimulus/audit.py --live
```

例如把以下两拍保存为 `drive-ram.json`。地址 4 先写入 3，随后写使能关闭，读地址改成 4。原版在 86、96 ns 依次读到 0 和 3。故障 A 在首拍可见，B 和 C 在第二拍可见。第二拍只改成 wd=3 后，B 在这段输入内不再可见。可用 [SV 队列课文的 XSim 测试](../../tests/lesson_vectors.py)对照[两次实测](../../research/acceptance/v5-lesson-vectors.log)。

```json
{"id":"drive-ram","vectors":[[1,4,3,0],[0,4,2,4]]}
```

## 一次提交如何判定

1. [生成器](hdl.py)核验原始 RTL 摘要，复制并重命名模块，另做三份单一故障的副本。每处文本替换都必须唯一命中。教学变体只存在于本次临时构建。
2. [运行入口](run.py)校验整数表，编译四个实例与固定结构的 SV 测试台。四路共享时钟、复位与输入。控制台逐拍值和时间戳需要对应 [Python 预测](models.py)。再从 VCD 核对输入、初始化、时钟和采样输出。任一记录不符均终止判分。
3. A、B、C 分别与同一拍的原版比较，记录首次不同，也单独统计请求、使能等场景。场景出现和输出不同回答两个问题。学习变异测试方法可参照 [MCY 方法说明](https://mcy.readthedocs.io/en/stable/methodology.html)。本实验使用预先定义的 12 个教学故障和本地运行器。
4. 只要至少一个故障显现，就按长度递增枚举保持原顺序的非空子序列，用模型查找检出集合完全相同的最短输入。发现更短输入后还会以全新状态重新运行四路 RTL。最短只针对本次输入的删拍操作。不同故障的首次可见时刻、场景计数和内部触发条件仍可能变化。
5. 页面可分别导出完整或缩短的 VCD。Markdown 报告包含原始输入、原始与缩短后的读数、位置映射和复现说明。学习备份保留输入和文字，导入后可重新运行。浏览器的实测缓存只用于回看。

[离线证据](evidence.json)由四个定向方案与四个删拍方案组成。普通审计只读档案，`--live` 重新执行但不改存档。维护者可用 `--record` 重新生成。更多测试见 [API 和跨模拟器校对](../../tests/stimulus.py)、[浏览器验收](../../tests/stimulus_ui.py)。课堂检出数与整机项目测试总数单独记录。
