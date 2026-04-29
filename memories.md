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
