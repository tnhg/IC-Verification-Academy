# 缓存、写回与存储接口工程复核

北京时间 2026 年 12 月 30 日。本轮选择能在 CPU 读回以外证明主存可见性的项目，兼顾等待期间的保持、字节使能和组冲突。

## 检索和筛选

- [GitHub 仓库检索](cachewb-search.json) 涵盖缓存、写回、AXI-Lite、Wishbone、APB 与总线仲裁，20 个查询各取前 30 项，命中 134 条，忽略大小写按 owner/repo 去重后 118 个名称。另通过网页搜索发现 [缓存候选](https://github.com/KaranJawale/direct-mapped-cache-controller)、[写直达候选](https://github.com/farrukhzaf/cache-controller-verilog) 和入选项目的 README。
- [快照清单](cachewb-snapshots.json) 记录 43 份 GitHub 默认分支 ZIP 的提交、总文件数和 SHA-256。许可线索 36 份 MIT、3 份 Apache-2.0、4 份未识别。对 HDL、仿真入口、测试台与自检语句初筛，重点项目另查许可原文和脚本。只有入选项目完成固定提交取源与完整 CI 仿真。
- [其他平台检索记录](cachewb-other-platforms.json)中，GitLab API 成功检索 5 次，得到 17 个名称，对 4 个项目另查许可、提交和文件树。每次项目检索最多取前 50 条，每份文件树最多取 100 条，达到上限的文件树已标注。Gitee 五次返回空数组。Codeberg 查询返回 HTTP 429，不算空命中。

## 唯一入选项目

[tcheol/cache-controller](https://github.com/tcheol/cache-controller/tree/3d34592fa1ee771b68270c36dc8f1c8941d91d8d) 使用 [MIT 许可](../../labs/cachewb/vendor/cachewb/LICENSE)。按完整提交号重新下载 ZIP，除顶层目录名外，11 个相对路径与文件内容完全相同。[清单与摘要](../../labs/cachewb/source.json) 保留 ZIP 和逐文件记录。

1. 审查 [原始工作流](../../labs/cachewb/vendor/cachewb/.github/workflows/ci.yml)、[控制器](../../labs/cachewb/vendor/cachewb/rtl/cache_controller.v)、[主存模型](../../labs/cachewb/vendor/cachewb/tb/main_memory.sv)、[上游自检](../../labs/cachewb/vendor/cachewb/tb/tb_cache_controller.sv) 及商用模拟器辅助脚本。选择工作流正式支持的 Icarus 全部四组参数，临时目录隔离仿真与工具解包。没有运行 ModelSim 商用前端、安装系统依赖或上传 CI 制品。
2. 1、2、4、8 路每组 10 个测试阶段全过。每种配置核对末尾 4,096 个主存字，共计 22,461 次上游计数检查。随机响应数字以 [原始运行日志](../../labs/cachewb/logs/cachewb.log) 为准，上游 ModelSim 示例的随机统计并非逐项复现目标。保留 3 类 Icarus 提示，Verilator 9 条零扩展、1 条地址低位未用提示，Yosys 两条数组展开提示。原始命令均成功，诊断逐项解释见 [README](../../labs/cachewb/README.md)，完整综合记录见 [synth.log](../../labs/cachewb/logs/synth.log)。未作零警告、RAM 类型或物理实现达标声明。
3. [独立建模](../../labs/cachewb/model.py) 以各路访问时间预测替换结果，CPU 和主存分开记录。[独立探针](../../labs/cachewb/probe.sv) 仅读外部引脚。另测 12 组参数、16 个字节使能。覆盖首末组、行内每个字、最后一个对齐地址、交付与等待，所有主存写事务逐笔复核。32 位地址和数据，字地址对齐，CPU 一次一笔。
4. [注错](../../labs/cachewb/logs/cachewb.fault.log) 只在副本中用新标签替代写回旧标签。第 12 拍 CPU 正确读回，第 15 拍采样到错误写回地址，第 17 拍确认后真正错写主存，报错终止。另用 22 个错误日志和 12 个损坏的结果文件验证离线拒收。

## 未入选示例

- [farrukhzaf/cache-controller-verilog](https://github.com/farrukhzaf/cache-controller-verilog/tree/708da0de373e945225215d169fdb775062a7ee27) 文档引用 testbench/tb_cache_controller.v，归档里没有该文件，无法按文档完整执行。
- [KaranJawale/direct-mapped-cache-controller](https://github.com/KaranJawale/direct-mapped-cache-controller/tree/5decd3be6126bf497c1611c583ba1385bbd29fcc) 有验证文档和测试台，固定候选归档缺少可核对的根目录许可文件，暂不分发。
- [harshvsrd/cache_controller_4way](https://github.com/harshvsrd/cache_controller_4way/tree/ab58511297700cc28e98c761052ef9c89ef93df1) 的运行脚本依赖固定的外部工作区并打包目录，未执行。其展示型测试不足以替代本轮的主存可见性核对。
- [amr-essam95/setAssociativeProject](https://gitlab.com/amr-essam95/setAssociativeProject) 未从 API 和文件树确认可分发许可。[suoglu/axi-lite-slave](https://gitlab.com/suoglu/axi-lite-slave) 的首 100 项已见配套 IP 与驱动，未完整验证依赖和仿真。[wishbone-gen](https://gitlab.com/ohwr/project/wishbone-gen) 是生成工具，[vme64x-core](https://gitlab.com/ohwr/project/vme64x-core) 带有子模块配置，两者均未完成符合本轮目的的本机验证。
