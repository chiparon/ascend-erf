本文件规范总体纲领。
当对话开始时，阅读此文件，其将作为理解项目本身的桥梁和开发工作的交接。
本项目目标：在算子开发比赛中获取更高的分数。
`competition.md` ：获取比赛的内容、规范和分数公式等前置知识。
worklog/ ：工作日志文件夹。负责存储每个对话的工作日志。
`memories.md`: 记录关键内容。
asc-devkit-master-examples/: 记录ascendc的一些教学文件。可以作为结构的参考。但是我阅读比赛要求时发现只需要实现特定的文件即可。

本机开发环境：win11
ASCENDC开发framework的算子，主要实现
> op kernel侧的
>- erf_tiling.h
>- erf.cpp
>- tiling_key_erf.h
>
>op_host 侧的
>- erf.cpp

当前`src/op_host`和`src/op_kernel`还保留/补充各自的`CMakeLists.txt`，用于镜像官方自定义算子工程结构。比赛核心修改仍以上述四个源码/头文件为主，但提交或云端构建若按目录工程编译，需要确保这两个 CMake 文件随同目录存在。

除了赛题本身的开发，还建议生成一个notebook的测试算子文件，将在云notebook用Ascend算卡进行自己的测试。
云notebook验证时运行的是一整个自定义算子，而不是单独的某个源码文件。因此当需要生成云端验证材料时，应在`./test/`下生成完整的自定义算子工程结构，至少包含可编译、可加载、可调用该算子的必要目录、构建脚本、host侧调用/测试代码、kernel侧实现文件和notebook验证入口。比赛正式开发仍以题目要求的核心文件为主，但云端自测交付物必须能作为完整算子工程独立运行。
当需要生成时我会下命令，生成在./test/

每次对代码有改动后，在工作日志中留痕。每次有突破性进展（优化思路的新增，测试分数等）计入`memories.md`。

## 提交结果、评分与版本管理

平台 traceback 中的“最优用时”会随竞赛进行动态变化，因此不同提交的当次 reported score 不能直接横向比较。每次拿到新的平台反馈后，应执行以下流程：

1. 将原始反馈文件放入 `traceback/`，文件名保留提交时间、pass/compileerror、提交序号。
2. 若是 pass 结果，运行 `python scripts/update_erf_scores.py`，刷新 `results/erf_submission_cases.csv`、`results/erf_submission_scores.csv` 和 `results/erf_submission_scores.md`。
   - 若同一个反馈文件中包含多张 pass 结果表，脚本会按 `run_no` 拆成同一提交的多次运行，例如 `21`、`21.2`，用于观察数据漂移。
   - 若某个 run 出现 `Time Limit Exceeded` 或缺失用时，脚本会保留该 run，但对应分数标为 `NA`，不参与有效提交优劣排序。
   - 若文件名形如 `21th-pass-7`，表示第 21 轮策略的第 7 次采样；脚本会优先解析开头的 `21th` 作为提交/策略号，并把 `pass-7` 作为 run 序号。
   - 若文件名形如 `17th-rerun-1`，表示第 17 轮稳定基线的补充采样；脚本会记作 `17.2`，因为历史原始第 17 次结果占用 `17` / run 1。
   - 策略级聚合结果见 `results/erf_strategy_summary.csv` 和 `results/erf_strategy_summary.md`，用于比较多次采样后的均值、中位数和波动范围。
3. 比较提交优劣时，优先看统一口径：
   - `score_latest_reported_best`：使用最新一次 pass traceback 的最优时间向量重算所有提交。
   - `score_min_reported_best`：使用已见过的每个测试点 reported best 的历史最小值重算。
   - `score_our_min_time`：使用我们所有提交中每个测试点的最小运行时间重算，用于观察代码本身相对我们自己的最佳组合差距。
   - `score_reported_best` 只作为当时平台口径记录，不作为跨日期最终判断依据。
4. 每次提交反馈处理完后，在 `worklog/` 记录本轮代码思路、逐点变化、是否保留；若有结论性经验或最好成绩变化，写入 `memories.md`。
5. 每次平台提交对应的本地代码状态都应做 git commit，commit message 标注提交序号与核心方法，例如 `submit 21: rank-aware 2D tiling window`。若仓库配置了 remote，commit 后执行 push；若未配置 remote，应在回复中说明只能本地 commit，不能 push。
