# 上升沿、窗口和补码

从[采样窗口](http://127.0.0.1:38180/#/lesson/sv-word-start)开始，第二步转到[符号转换](http://127.0.0.1:38180/#/lesson/sv-cast-order)。两道题用固定的数字测试字，均为课堂自编示例。它们只验证这几段示例代码，未用于判定其他项目通过。

## 线路时序

[NXP UM11732，3.1 和 3.2 节](https://www.nxp.com/docs/en/user-manual/UM11732.pdf#page=4)给出了串行位序、采样边沿与 WS 的提前量。在本例中选择下降沿驱动、上升沿采样，用 8 位字让学员可以完整手算。第二组每槽固定 12 拍，多出的 4 位由本例驱动成零。槽宽和字长属于本练习的参数。

[SystemVerilog 代码](../../labs/exercises/src/serial-window.sv)将 00、85、52、FF、C0、01 连续发出。为观察晚一拍的结果，最后增加一个全零保护字的首位。以每次看到 WS 翻转为相对 0，早、正确、晚三组分别从 0、1、2 开始取 8 位。移位寄存器每次都移入当前比特，检查器在相对 +9 汇总。一个槽最后的相对 +8 可以同时是下一个槽的相对 0。

| XSim 观测 | 槽宽 | 期望 | 提前一拍 | 对齐 | 晚一拍 |
| --- | --- | --- | --- | --- | --- |
| 上一字末位为 1 | 8 | 52 | A9 | 52 | A5 |
| 上一槽以零补齐 | 12 | 52 | 29 | 52 | A4 |
| 下一字首位为 1 | 8 | FF | 7F | FF | FF |
| 本字后面还有补零 | 12 | FF | 7F | FF | FE |

[归档](../../labs/exercises/logs/serial-window.log)共 50 + 74 行 PIN 与 12 行 CHECK。Python 检查器在 [run.py](../../labs/exercises/run.py) 独立拼出线路比特串后按下标切片，核对引脚、移位结果、三种窗口与整字补码。12 个字全部对齐。提前和晚一拍各错 10 个。每种错误都有两个字碰巧通过。课程中“窗口位”代表选定起点下的接收位置，光标保持显示当前拍。

## 同一个字的两种类型

[第二道代码](../../labs/exercises/src/shift-cast.sv)固定低字节为 85。XSim [原始记录](../../labs/exercises/logs/shift-cast.log)显示 42、C2、42。算术移位前改变左操作数的有符号属性，才会改变补入位。八位补码 C2 表示 −62。对负奇数不要默认向零取整的除法可代替算术右移。

页面上 85 以外的输入是浏览器演算。[交互测试](../../tests/word_scope_ui.py)用 Python 的有符号整数向下整除，核对 256 种低字节和三种表达式。它们没有被计作 256 次 XSim 运行。

## 本机复跑

```text
python -B labs/exercises/run.py serial-window --audit
python -B labs/exercises/run.py shift-cast --audit
python -B tests/regression.py serial-window shift-cast
python -B tests/word_scope_ui.py
```

前两行只读归档，第三行需 Vivado 2023.2 的 XSim 命令可用，第四行用 Chrome 和 Playwright。见[仿真验收](../acceptance/v25-words-live.log)、[界面验收](../acceptance/v25-word-ui.log)和[试学记录](frame-review.md)。
