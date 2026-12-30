# 用 32 路请求评审两种存储映射

打开[性能评审](http://127.0.0.1:38180/#/lesson/job-bank-study)，拖动“追踪客户端”，比较步长 32 和 33。两组实验都从字地址 0 开始。再选步长 33、首址 5，看看为什么最多排队的请求从 32 笔变成 8 笔。

## 哪些数字来自运行

- [运行方法与边界](../banks/README.md)列出原项目的 32×32 和 32×32_xor 配置。两组均有 4,096 个字。T12 从启动到最后一次请求获准计时，响应端一直就绪，见[测试入口](../banks/vendor/banks/tb/test_scratchpad.py#L292)与[虚拟序列](../banks/vendor/banks/tb/env/sequences.py#L74)。
- 图上方的拍数来自[本机重新生成的 T12 表](../banks/logs/study.md)。[项目验收](../banks/checks.py)还核对每组原始 CSV、仿真报告和模型预测。完整归档在 `labs/banks/logs/banks.full.tar.xz`。
- [客户端字地址](inputs.json)由固定版本的 [warp_workloads](../banks/vendor/banks/tb/env/sequences.py#L53) 和 [bank_of](../banks/vendor/banks/tb/env/ref_model.py) 重建。复核程序只取两个固定函数，先校验文件摘要。前 15 组左右地址逐项相等。hot_bank 分别从本映射的 B0 选地址。柱高由字地址计算，首末获准之间的实测拍数另从表格读取。
- 十批评审按“互不重叠、只加各批获准拍数”的假设计算。步长 32 的批数为 n 时，线性映射共 32n + (10 − n) 拍，异或映射共 n + 32(10 − n) 拍。各五批时均为 165 拍。未测混合调度、返回时延和实现后的吞吐率。

## 复核

在仓库根目录执行 `python -B labs/bankstudy/audit.py`。更新教材时，先按[仲裁器说明](../banks/README.md)跑完完整矩阵，复核归档后再使用 `--record` 重新生成地址和摘要。页面也会校验两份摘要，并逐行比较 32 个分区的最大请求数和实测值。
