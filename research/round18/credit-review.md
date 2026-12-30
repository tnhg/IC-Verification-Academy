# 第 18 轮 · 信用流控与 UVM 记分板复核

北京时间 2026 年 12 月 30 日，归档标识 round18。目标为有真实多笔在途请求、按序检查、复位清空和完整自检的开源工程。

## 检索记录

- [GitHub 检索清单](credit-search.json) 记录 34 个查询，每个最多取前 30 个结果。280 次命中，按 owner/repo 忽略大小写去重后 224 个名称。关键词涉及流水线、乱序比较、流控、包路由、记分板、信用等。
- [候选快照与其他平台](credit-snapshots.json) 包含 87 份 GitHub 默认分支 ZIP 的版本、文件数和 SHA-256。根目录许可初筛 MIT 66、Apache-2.0 六、其他未分类一、未识别 14。入选者另按提交重新下载比对。GitLab 七个成功查询得到 76 个路径，含大量搜索歧义，例如体育比分和软件流水线。初次 reorder buffer 查询曾收到 HTTP 429，重试成功返回空列表。另记录两份候选的许可、版本与树。Gitee 五条查询均返回空数组，Codeberg 遇到 HTTP 429。
- 命中数只反映搜索范围。未把未读、不可确认许可或仅具备初筛条件的仓库列入课程。

## 原版审查与两轮实跑

[CreditBridge-DV](https://github.com/meetbhadra701-cloud/creditbridge-dv/tree/c619dc283a9b6e49dae6d36e19552d06afe3a28b) · [Apache-2.0](../../labs/credit/vendor/credit/LICENSE) · [54 文件清单](../../labs/credit/source.json)。默认分支 ZIP 与提交 ZIP 的顶层目录名不同，逐文件内容比对一致。审查 Makefile、五个 shell 入口、RTL、即时和并发断言、两类测试台、监视与记分板、随机约束和功能覆盖后在独立 WSL 临时目录运行。所有变异只作用于临时副本。

1. 上游固定 Verilator 5.052、Verilator 适配的 UVM 2020.3.2。按说明的精确提交构建。上游 [工具文档](../../labs/credit/vendor/credit/docs/REPRODUCIBILITY.md)、[本机工具脚本](../../labs/credit/runtime.py) 和 [构建记录](../../labs/credit/logs/build.log) 分开保存。基础包使用平台既有的 GCC 10.5 与 Z3 4.13.3。临时运行不安装或替换系统依赖。
2. [定向实测](../../labs/credit/logs/credit.log) 运行 lint、12 个定向场景与深度 1、3 的各一个补充点。常规入口通过数为 14。验证环境原版 lint 没有新增豁免，UVM 构建沿用原作者的 -Wno-fatal，锁定每次 306 条位宽诊断。宏扩展 302 条，4 条来自 4 位无符号信用值向 32 位扩展。限制和位置全部在 [教学说明](../../labs/credit/README.md)。
3. [完整报告](../../labs/credit/logs/credit.full.log) 验证 UVM 冒烟、11 个随机种子、覆盖压力、复位、额度归还和三个覆盖目标类。两次调试重放证明随机 1 与 2 的输入序列确实不同。合并 19 份正例库，52/52 个功能覆盖桶全部命中。行覆盖 28.7%，不能等同功能覆盖。压力种子 404 在本机发收各 37，作者记录各 36，工具版本有差异，以本地证据为准。
4. 定向和 UVM 变异各检出全部五种故障。UVM 顺序、TLAST、复位指针错误均退出 0，却分别触发 75、16、8 个 SB_MISMATCH。另确认复制原件无错误，故意请求不存在的测试触发 INVTST，归为运行环境故障。压缩归档保留每次数据库、命令、编译结果、运行输出、变异源件及摘要供离线核对。
5. [独立参考队列](../../labs/credit/oracle.py) 和 [探针](../../labs/credit/probe.sv) 另检查四组深度和额度。总计 180,328 拍、77,717 笔接收、66,959 笔发送、10,758 笔复位丢弃。额度 1 的上界在一位端口上恒真，最初独立探针直接实例化上游即时断言会报告 CMPCONST，最终在此配置显式检查两条有效安全规则及精确额度，原版脚本未改。平台 [负例](../../labs/credit/logs/credit.fault.log) 第 8 拍沿后首错、第 9 拍握手报错。
6. 外部信用协议信号为教学定义，输出 valid 即发送。只验证列明的参数与场景。UVM 记分板以引脚采样为准，两个分析 FIFO 不承担比较顺序，长跑时未排空的观察记录会累积。没有声称商用仿真器交叉验证、PCIe/CXL 兼容或形式完备。

## 其他候选

- [ed766/AXI4-QoS-Fabric-DV](https://github.com/ed766/AXI4-QoS-Fabric-DV/tree/ee45f7f1c2471a6f297b4f0c4de68df0518a3c4c) 同时包含自有模型、UVM、跨时钟、仲裁和更多工具目标，可留给后续进阶。此次未完成它的全套回归。
- [Mahendr99ar/pkt-switch-uvm](https://github.com/Mahendr99ar/pkt-switch-uvm/tree/1926ec6d5063670a9f9b1bb564d6c15cb06fa4c7) 把自由工具检查和 XSim UVM 分成两路。待独立复现全部入口后再考虑收录。[verification-explorer/out_of_order_comparator](https://github.com/verification-explorer/out_of_order_comparator/tree/62e81c640df40b863b1b7a792590200a37f94b3b) 侧重独立 UVM 比较器，与本轮完整接口 RTL 目标不同。
- GitLab [uvm-axi-4-lite-verification](https://gitlab.com/himavanth-projects/uvm-axi-4-lite-verification) 无法从此次元数据确认许可。[OpenPOWER A2O](https://gitlab.com/openpowerfoundation/a2o) 标记 Apache-2.0，文件树查询达到 100 项上限，暂不作完整工程准入判断。以上为筛选阶段的记录，不列为仿真失败。
