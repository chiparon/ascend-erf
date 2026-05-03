# Memories

## Compile Error 修复规范

- 提交前必须检查文件内容没有错位：`src/CMakeLists.txt` 才能以 `cmake_minimum_required` 开头，`src/op_host/erf.cpp` 必须以 C++ `#include` 开头；如果 traceback 显示 `.cpp` 内出现 CMake 语句，优先排查提交包/复制步骤。
- `op_host` 的 `AddConfig` 只能使用评测 CANN 支持的 socVersion。本次 CANN 8.5.0-beta.1 不接受 `ascend950`，当前保留 `ascend910`、`ascend310p`、`ascend310b`、`ascend910b`、`ascend910_93`；不要再盲目加入示例里的新 socVersion。
- framework 算子 CMake 尽量显式绑定源文件：`op_host/CMakeLists.txt` 用 `set(host_src erf.cpp)`，`op_kernel/CMakeLists.txt` 显式写 `OP_TYPE Erf` 与 `KERNEL_FILE erf.cpp`，避免 `GLOB` 或只扫目录导致多文件/错文件参与编译。
- kernel 侧 `GET_TILING_DATA` 后不要把生成对象直接按 `optiling::ErfTilingData&` 传递；更稳的做法是在入口处取出普通字段，再把 `uint32_t totalLength/tileLength` 传给 helper。
- tiling 字段名以 kernel 编译生成的 `kernel_meta/*_tiling_data.h` 为准。本题在最终可编译路径中字段是 `tilingData.totalLength`、`tilingData.tileLength`，不是源码宏提示里的 `totalLength_`、`tileLength_`。
- 不要设置无必要的非零 `SetTilingKey`，除非 kernel 里确实有对应 tiling key 分支和构建产物；否则可能造成运行时查找错误或 kernel 变体不匹配。
- 遇到全 fail 先看 traceback 判断是否构建失败。只有 host/opbuild/kernel 编译全部通过后，测试点耗时和精度反馈才具有运行期分析意义。

- 2026-04-29：赛题实际是 float32 ND 张量 `erf(x)`。此前记录的 `addcmul_tiling.h`、`addcmul.cpp`、`tiling_key_addmul.h`、`addmul.cpp` 是错误文件名；正确核心文件是 `src/op_kernel/erf_tiling.h`、`src/op_kernel/erf.cpp`、`src/op_kernel/tiling_key_erf.h`、`src/op_host/erf.cpp`。
- 2026-04-29：第一版核心实现放在`src/op_kernel`和`src/op_host`。采用 `erf(x) ~= x * P(x^2)` 的 17 阶奇多项式近似，末尾截断到 `[-1, 1]`；本地 Python 估算 float32 Horner 在 `[-10, 10]` 最大绝对误差约 `2.85e-5`、最大相对误差约 `8.99e-5`。
- 2026-04-29：tiling 首版采用真实长度均分，不对总长度做全局 32B 扩展；地址和长度 32B 对齐时用 `DataCopy`，非对齐尾块用 `DataCopyPad`。host 侧用每核约 2048 元素的启发式选择 `blockDim`，小 shape 避免开太多核，大 shape 尽量吃满平台 AIV 核数。
- 2026-04-29：确认正确入口后已收敛为单一 `Erf` OpType 和 `erf` kernel 入口，不再保留 `Addcmul`/`AddMul` 命名兜底。
- 2026-04-29：提交 fail 后确认`base/`官方参考与`src/`当前逻辑一致，失败更可能来自第一版近零相对误差余量过小。已将 `src/op_kernel/erf.cpp` 的 17 阶奇多项式重新拟合到 `|x| <= 2.9`，本地 float32 Horner 模拟在 `[0,100]` 内最大绝对/相对误差约 `4.2e-5`；同时在 host 配置中补充 `ascend950`。
- 2026-04-29：第二次提交仍全测试点 fail 后，判断问题更像结构/入口/kernel未执行。已把 kernel 切到官方 `AscendC::Erf<float, false>` 高阶 API，移除 `TILING_KEY_IS(k1) || TILING_KEY_IS(k2)` 执行保护，额外提供 `erf_custom` framework 风格入口，补充 `src/op_host/CMakeLists.txt`、`src/op_kernel/CMakeLists.txt`，并将 `ErfTilingData.totalLength` 收窄为示例常用的 `uint32_t`。
- 2026-04-29：第三次仍全 fail 后继续收敛：移除 host 非零 `SetTilingKey`，撤掉额外 `erf_custom` 入口，`AscendC::Erf` 计算长度按 8 个 float 对齐，host 暂时强制 `blockDim=1`，并调整根 CMake 中 `ASCEND_COMPUTE_UNIT` 在 `find_package(ASC)` 之前设置。
- 2026-04-30：读取 `traceback/第三次提交.txt` 后确认第三次提交是构建期失败：评测在编译 `op_host/erf.cpp` 时读到了根 `CMakeLists.txt` 内容，说明提交包文件内容错位。已将 host/kernel CMake 改为显式指向 `erf.cpp`，并恢复多核 host tiling；提交前必须检查 `op_host/erf.cpp` 第 1 行是 C++ include 而不是 `cmake_minimum_required`。
- 2026-04-30：读取第一次、第二次、第四次 traceback 后确认它们均因 `.AddConfig("ascend950")` 在评测 CANN 8.5.0-beta.1 中无效而构建失败。已从 `src/op_host/erf.cpp` 移除 `ascend950`，后续不要再加入该 socVersion，除非评测环境 traceback 明确支持。
- 2026-04-30：第五次提交进入 kernel 编译，证明 host/opbuild 已过。新错误是 `GET_TILING_DATA` 生成字段为 `totalLength_`/`tileLength_`，且类型不应按 `optiling::ErfTilingData&` 传递；已改为 kernel 入口直接读取下划线字段，并让 `RunErf` 接收普通 `uint32_t` 参数。
- 2026-04-30：第六次 traceback 证明 kernel 编译实际使用的生成版 tiling data 字段是 `totalLength`/`tileLength`，不是源码宏提示中的下划线字段。已保留普通 `uint32_t` 参数传递方式，只将入口字段访问改回 `tilingData.totalLength` 和 `tilingData.tileLength`。
- 2026-04-30：第七次提交 `20260430002543-pass-7th` 已通过。当前可用 baseline 为：官方 `AscendC::Erf<float, false>` 计算、多核 host tiling、CMake 显式绑定 `erf.cpp`、无 `ascend950`、无非零 tiling key、入口读取生成版 tiling data 的 `totalLength/tileLength` 字段。
- 2026-04-30：在第七次 pass 规范基础上恢复第一版性能优化思路：`src/op_kernel/erf.cpp` 改回手写 17 阶奇多项式 `x * P(x^2)`，但保留无 tiling key、无 `erf_custom`、普通 `uint32_t` tiling 参数、生成版字段 `totalLength/tileLength`、显式 CMake 等过编译规范。采用重拟合安全系数，本地 float32 Horner 模拟 `[0,100]` 最大绝对/相对误差约 `4.2e-5`。
- 2026-04-30：第八次提交 `20260430161813-pass-8th` 已通过。17 阶手写多项式相对第七次官方 `AscendC::Erf` baseline 只有小幅收益：大规模点从 `1.73/1.74/2.17/2.17/1.56/5.30ms` 约降到 `1.66/1.66/2.14/2.14/1.52/5.14ms`，小规模点多在微秒级小幅波动。后续冲分重点不应只换公式，而要尝试减少 `PipeBarrier`/临时 buffer 开销，或按长度分派官方 API 与手写多项式路径。
- 2026-04-30：第九轮先实施 barrier 精简版：保留第八次已 Pass 的 17 阶安全系数，移除 `src/op_kernel/erf.cpp` 中 Horner 链和最终 clamp 前后的显式 `PipeBarrier<PIPE_V>`。13/15 阶低阶候选的普通加权拟合暂未满足 `1e-4` 精度，先不降阶。本地 float32 误差仍约 `4.22e-5`；平台风险主要在连续同 buffer vector 指令的数据依赖处理，若失败需回退为部分 barrier 版本。
- 2026-04-30：第九次提交 `20260430165654-pass-9th` 已通过，证明无显式 `PipeBarrier<PIPE_V>` 的 Horner 链在平台上可正确运行。相对第八次，第 4/5/10/11 点有小幅收益，第 3/6/9 基本持平，第 1/7/13 小规模点回退。当前建议保留 barrier 精简版；下一轮优先尝试按 `totalLength` 混合官方 API 与手写多项式，或继续搜索 15/13 阶低阶系数。
- 2026-04-30：第十轮实现混合多项式路径：`totalLength <= 2048` 走第八版带 barrier 的稳定 17 阶 Horner，`totalLength > 2048` 走第九版无显式 barrier 的快速 Horner。选择带 barrier 小规模路径而非官方 API，是因为第八版在第 1/7/13 回退点上比第七版官方 API 更好；阈值对齐 host 的 `MIN_ELEMS_PER_CORE=2048`。本地误差仍约 `4.22e-5`，需平台验证第 4/10 等点是否被阈值误伤。
- 2026-04-30：第十次提交 `20260430172632-pass-10th` 已通过，但按赛题公式估分约 `1107.13`，低于第九次约 `1121.29`。混合路径修复第 2/7/13 等点，却误伤第 4/5/10；`totalLength <= 2048` 阈值太粗。第十一轮回到全快速无 barrier 路径，并把 `BUFFER_NUM` 从 2 降到 1，以验证当前串行 tile 流程是否可通过减少队列/UB 开销改善小点。
- 2026-04-30：第十一次提交 `20260430174856-pass-11th` 已通过，但估分约 `1072.97`，低于第九次。`BUFFER_NUM=1` 明显改善第 1/7/13，却拖慢大规模点；因此第十二轮改为模板化缓冲数，`totalLength <= 2048` 用单缓冲，其他用第九次双缓冲快速路径，验证能否合并小点收益和大点稳定性。
- 2026-04-30：第十二次提交 `20260430185615-compileerror-12th` 失败于 kernel 编译，原因是类模板 `KernelErfPolyFast<QUEUE_BUFFER_NUM>` 内访问依赖类型 `TQue<..., QUEUE_BUFFER_NUM>` 的成员模板时必须写 `.template`，例如 `inQueueX.template AllocTensor<float>()`、`outQueueY.template EnQue<float>(...)`。已补齐五处 `.template`，算法和分支不变。
- 2026-04-30：第十三次提交 `20260430190438-pass-13th` 已通过，模板化单/双缓冲分派可用。估分约 `1116.04`，低于第九次约 `1121.29`；第 4/10/11 改善明显，但第 5/8 被 `totalLength <= 2048` 单缓冲阈值误伤。第十四轮将单缓冲阈值收窄到 `1024`，验证能否保留小点收益同时修回第 5/8。
- 2026-04-30：第十四次提交 `20260430191650-pass-14th` 已通过，估分约 `1116.88`，略高于第十三次但仍低于第九次。`1024` 阈值改善第 1/7/13，却回退第 4/10/11；仅按 `totalLength` 做单/双缓冲分派不够稳。第十五轮回到第九次固定双缓冲 kernel 主线，只把 host 的 `MIN_ELEMS_PER_CORE` 从 `2048` 改为 `1024`，单独验证并行粒度。
- 2026-04-30：第十五次提交 `20260430192755-pass-15th` 已通过，但估分约 `1074.38`，显著低于第九次。`MIN_ELEMS_PER_CORE=1024` 过早多开核，拖慢第 2/5/7/8/11 等点；后续回退到 `2048`。第十六轮单独测试 `DEFAULT_TILE_LENGTH=4096`，看降低 UB tile 占用是否能改善小中规模点。
- 2026-04-30：第十六次提交 `20260430194022-pass-16th` 已通过，但估分约 `1071.41`，低于第九次。`DEFAULT_TILE_LENGTH=4096` 改善第 1/7/8/11/13，却拖慢大规模点和第 4/10；后续回到 `8192`。第十七轮测试保守分核：`MIN_ELEMS_PER_CORE=4096`。
- 2026-04-30：第十七次提交 `20260430194851-pass-17th` 已通过，估分约 `1122.80`，小幅超过第九次约 `1121.29`，当前最佳。`MIN_ELEMS_PER_CORE=4096` 改善第 1/2/5/7/13，但回退第 4/10/11；第十八轮改试中间值 `3072`。
- 2026-04-30：第十八次提交 `20260430203700-pass-18th` 已通过，但估分约 `1091.76`，明显低于第十七次。`MIN_ELEMS_PER_CORE=3072` 修复第 4/10，却损失第 2/5/7 等关键收益；当前代码已回到第十七次最佳阈值 `4096`。
- 2026-04-30：第十九轮从第十七次最佳主线继续开枝，只改 host tiling 的 `MIN_ELEMS_PER_CORE=5120`。意图是向右侧更保守分核小步探测：若第 1/2/5/7 继续改善且大规模点持平，再试 `6144`；若第 4/10/11 继续回退且无新增收益，回到 `4096`。
- 2026-05-03：第十九次提交 `20260503151442-pass-19th` 已通过，但估分约 `987.44`，显著低于第十七次。`MIN_ELEMS_PER_CORE=5120` 让第 2/5 点从 `5.72/5.60us` 退化到 `10.66/11.02us`，说明更保守分核会造成中小规模点并行度不足；当前代码已回到第十七次最佳阈值 `4096`，后续不应继续盲试更大的 `6144`。
- 2026-05-03：第二十轮改为局部阈值实验：默认仍用第十七次最佳 `MIN_ELEMS_PER_CORE=4096`，但当 `totalLength` 落在 `(3072, 4096]` 时用 `3072`，目标是只复现第十八次在第 4/10 的 2 核收益，避开第 2/5/7 的全局 `3072` 误伤。
- 2026-05-03：第二十次提交 `20260503153131-pass-20th` 已通过，但估分约 `1065.61`，低于第十七次。局部 3K-4K 增核改善第 1/4/13，却回退第 5/7/10/11，说明仅按 `totalLength` 做局部阈值仍不稳；代码已移除 `GetElemsPerCore` 特化并回到第十七次最佳 `MIN_ELEMS_PER_CORE=4096`。
- 2026-05-03：第二十一轮把第 20 轮的长度窗口继续收窄为 rank-aware：默认 `MIN_ELEMS_PER_CORE=4096`，仅 `dimNum == 2 && 3072 < totalLength <= 4096` 时用 `3072`。这是验证第 4 点收益是否来自 2D 小窗口；若继续回退，应放弃 host 分核窗口。
- 2026-05-03：确认平台 traceback 的 reported best 会随竞赛动态变化，不同提交的当次 reported score 不能直接横比。已新增 `scripts/update_erf_scores.py` 和 `results/` 台账；以后每次 pass 后统一刷新 `score_latest_reported_best`、`score_min_reported_best`、`score_our_min_time` 三种重算分数，再判断代码优劣。当前统一口径下第十七次仍领先，但判断要以结果台账为准。
- 2026-05-03：第 21 次反馈 `20260503155951-pass-21th` 包含同一代码两次运行，确认存在明显数据漂移。脚本已支持把同一 traceback 内多张结果表拆成 `submit_id` 如 `21`、`21.2`。用最新 best 重算：第 17 次 `1071.735`，第 21 次 run1 `1052.011`，run2 `1084.011`；rank-aware 2D 小窗口版本高波动但有超过第 17 次的潜力，暂不立即回退，建议继续重复采样。
- 2026-05-03：第 21 次追加采样后，共 6 个 run，其中 `21.5` 第 15 点 TLE，脚本已支持 TLE run 分数记 `NA`。统一最新 best 口径下有效 run 为 `1055.300/1087.668/1073.846/1081.363/1085.634`；第 17 次同口径为 `1075.660`。rank-aware 版本均值/高分有优势但波动大。稳定点多为大规模 ms 点（C3/C6/C9/C12/C14/C15），不稳定点集中在微秒级小点（C1/C4/C7/C8/C10/C13）。单次 C15 TLE 因其它 run 稳定在 `5.14-5.15ms`，更像平台异常。
- 2026-05-03：新增 `21th-pass-7` 后，脚本已支持将该类文件名解析为第 21 轮第 7 次采样 `21.7`。统一最新 best 口径下第 21 轮有效 6 次 run 分数为 `1048.229/1079.834/1066.835/1073.548/1077.259/1063.572`，均值约 `1068.213`、中位数约 `1070.192`；第 17 次同口径 `1067.324`。第 21 轮目前是略优但高波动候选，3/6 次高于第 17 次，不能说稳定碾压。
- 2026-05-03：按用户要求，当前代码已回退到第 17 次稳定主线：host `DEFAULT_TILE_LENGTH=8192`、`MIN_ELEMS_PER_CORE=4096`，移除第 21 轮 rank-aware 2D 小窗口分支；kernel 保持固定双缓冲、无显式 barrier、17 阶 Horner。第 21 轮实验结果保留在台账中，仅代码状态回到稳定基线。
- 2026-05-03：第 17 稳定基线补充 5 次复测后，脚本已支持 `17th-rerun-N` 并新增策略聚合表 `results/erf_strategy_summary.*`。统一最新 best 口径下，第 17 策略 6 个有效 run 均值 `1064.870`、中位数 `1065.588`、标准差 `6.147`；第 21 策略 6 个有效 run 均值 `1068.213`、中位数 `1070.191`、标准差 `10.553`，另有 1 次 TLE。结论：第 21 略优但更不稳定，第 17 更适合作为稳定保底/查看基线。
- 2026-05-03：第 22 轮候选从第 17 稳定基线出发，主攻 data movement 而非继续猜 rank/长度窗口。`src/op_kernel/erf.cpp` 已将 per-core 分配从按元素均分改为按 8-float logical block 均分，使每个 core 的起始 offset 32B 对齐，除全局尾块外尽量走普通 `DataCopy` 而不是 `DataCopyPad`。公式、双缓冲、tileLength 和 host `MIN_ELEMS_PER_CORE=4096` 均保持不变，便于平台结果归因。
