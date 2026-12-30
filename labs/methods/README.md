# 亲手补全 UVM 方法

四题围绕同一种交易 beat。进入 [UVM 编程](http://127.0.0.1:38180/#/methods/write-copy)即可查看已验证的示例档案。可以先在纸上预测，修改方法，再点“编译并仿真”。实测成功和失败都可以导出完整测试台、原始日志和报告。修改代码后需要针对新草稿重新验证。编译期间可在同一页面切换课程，完成后返回题目查看。

| 练习 | 关注点 | 起始代码首差 | 参考实现 |
| --- | --- | --- | --- |
| [do_copy](http://127.0.0.1:38180/#/methods/write-copy) | 从源对象复制 lane、data、last、stamp | 第 2 条只改变包尾，初始代码遗漏 last | 8/8 |
| [do_compare](http://127.0.0.1:38180/#/methods/write-compare) | 忽略时间戳，按题目约定核对 X 和 Z | 第 2 对只改变通道，却被判断为相同 | 12/12 |
| [write](http://127.0.0.1:38180/#/methods/write-keep) | 每次广播都保留独立副本 | 第 7 ns 查首条记录时，原时间戳 1 变成 999 | 6/6 |
| [build_reply](http://127.0.0.1:38180/#/methods/write-reply) | 为发送前的响应复制两层编号 | 第一条检查中，序列号仍为 -1，事务号正确 | 6/6 |

练习彼此独立，固定模板会为另外三处提供实现。lane 是 2 位两态字段，data 是 8 位四态数据，last 是四态包尾，stamp 是 32 位无符号观测时间戳。build_reply 是课堂自定义方法。它测试预设顺序下的响应构造，实际 sequencer、driver 和 get_response 搭配使用请看[配套实验](../seqflow/README.md)。嵌套载荷的共享问题另见[对象实验](../objects/README.md)。

## 怎样复跑自己的代码

网页中“检查语法与预览”只校验本题开放的语法，并可输出未编译的源文件。点“编译并仿真”后，测试台才会真正交给本机 Vivado Simulator 2023.2。工作区需要 PATH 中的 xvlog、xelab 和 xsim 以及配套 UVM 1.2 库。从结果区下载 work.sv，在空目录执行下面三条命令。

```powershell
xvlog -sv -L uvm work.sv
xelab -timescale 1ns/1ps -mt 4 -L uvm classroom -s sim
xsim sim -sv_seed 1 -runall
```

逐行查看 OBS 后的编号、仿真时间和字段，再看 SUMMARY。只要发生任意一次不符合，测试台就汇总为一条 CONTENT 类型的 UVM_ERROR。计分依据是独立核对后的逐行结果。即使进程退出为 0，报错的记录仍显示未通过。本机预编译 UVM 库的宽 randc 会被当作 rand，日志保留 XSIM 43-4468 诊断。本练习不依赖随机化。

## 教学范围和实现

- [题目](cases.json)给出规则和参考写法。[语法解析器](language.py)只接受各方法允许的字段、表达式和调用，统一生成 [SV 模板](classroom.sv.in)中的语句。注释不参与编译。原始草稿会保留在浏览器中。比较表达式中的逻辑取反应写为 `!(条件)`。
- [向量与预期](vectors.py)决定每一轮的输入和检查点。[仿真入口](run.py)对输出逐项核对，并检查编译、种子、结束时刻和报告。课堂验证关注这 32 个检查点，不执行任意 SV 文件，也不证明所有输入均满足规格。
- [八份存档](logs)对应四题的起始写法与参考写法。档案和预览均不计分。新写法必须实跑才能点亮通过标记。正式报告可附入第 6、7、9 周作品。备份恢复草稿和进度，日志请单独保存。
- [跨实现测试](../../tests/methods.py)独立列出期望字段，核对错误输入、异常记录、并发和四种不同写法。[浏览器测试](../../tests/methods_ui.py)检查四题归档、源码预览、失效请求、报告和真实修改后的重跑。

在课程根目录执行以下命令。第一条仅核实归档。第二条实跑指定一题的两份内置实现。第三条验证独立测试里的不同写法。最后一条执行交互测试。维护者可用 `run.py all --record` 在两份实测都通过规定判据后更新相应归档和摘要。

```powershell
python -X utf8 -B labs/methods/audit.py
python -X utf8 -B labs/methods/run.py write-keep
python -X utf8 -B tests/methods.py --live
python -X utf8 -B tests/methods_ui.py
```
