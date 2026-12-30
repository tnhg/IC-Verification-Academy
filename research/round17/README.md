# 记分板课堂的输入、依据与复核

## 先拆开三个证据来源

1. [开源 ALU 工程](https://github.com/yzecharia/alu-uvm-testbench/tree/b64fdf16bda2dfb3ab7eff975551c45f1d624c5c)给出真实对照。[连接](../../labs/uvm/alu/tb/alu_classes/env.svh#L26-L33)中，命令监视器同时向覆盖收集器和分析 FIFO 发布。结果到达时，[记分板](../../labs/uvm/alu/tb/alu_classes/scoreboard.svh#L18-L44)尝试取命令并预测。这里用的是 start、done 和结构体。[平台实测](../../labs/uvm/logs/alu.log#L94)第一笔 206 + 198 得到 404，检查器另有非空和总数要求。
2. [OpenTitan 验证方法](https://opentitan.org/book/doc/contributing/dv/methodology/)描述了由验证环境独立于激励执行检查，并逐步放宽约束增加压力的思路。课堂采用固定输入序列，先读握手，再检查对象保存、顺序和收尾。这里没有执行 OpenTitan 的回归。
3. [本地 UVM 课堂](../../labs/scorecode/README.md)是独立练习，测试台提供已知响应，学生改写记分板。另一份[同步加法器](../../labs/exercises/src/due-cycle.sv)有具体的 RTL 与一拍时限，用于[迁移作业](transfer.md)。两者都不增加收录项目数。

## 自查表

| 入口 | 实际检查 |
| --- | --- |
| [试学笔记](learner.md) | 以新手视角从旧课逐项找前置知识，区分手算、单项、合跑和独立作品。 |
| [依据采样输入重新推算](../../tests/score_model.py) | [四张手算卡、十二份记录](../acceptance/v17-score-model.log)。另有三条只做模型预测的判据，在记录中标明。 |
| [浏览器逐拍核对](../../tests/score_ledgers.py) | [五项各两份归档](../acceptance/v17-score-ledgers.log)，每份逐个点开 74 拍，检查组切换、队列前后和手机宽度。 |
| [接口拒绝检查](../../tests/scorecode.py) | [错误输入、预览和归档](../acceptance/v17-score-http.log)。在临时目录改坏归档并验证读取失败。 |
| [SV 迁移实验](../acceptance/v17-sv.log) | 由课程 HTTP 服务重跑有序队列和一拍响应；源码摘要和完整记录保存在 [SV 目录](../../labs/exercises/logs/)。 |
| [课程路线](../acceptance/v17-browser.log) | 手机和桌面各走查 473 条路由，[日历](../acceptance/v17-calendar.log)和[学习记录](../acceptance/v17-study-ui.log)分开验收。 |

实测只覆盖这些版本、输入和工具。两种插入和删除方向在只关心返回顺序时可以等价。课堂额外检查下标 0 是最早一笔，才会在第 5 拍判出双向反转的差异。
