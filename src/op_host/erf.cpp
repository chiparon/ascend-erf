#include "../op_kernel/erf_tiling.h"
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

namespace optiling {
constexpr uint32_t BLOCK_SIZE = 32;
constexpr uint32_t FLOAT_SIZE = 4;
constexpr uint32_t ALIGN_NUM = BLOCK_SIZE / FLOAT_SIZE;
constexpr uint32_t DEFAULT_TILE_LENGTH = 8192;
constexpr uint32_t MIN_ELEMS_PER_CORE = 4096;
constexpr uint32_t RANK2_SMALL_MIN_ELEMS_PER_CORE = 3072;
constexpr uint32_t RANK2_SMALL_MAX_LENGTH = 4096;

static uint64_t CeilDiv(uint64_t value, uint64_t factor)
{
    return (value + factor - 1U) / factor;
}

static uint32_t GetElemsPerCore(uint64_t totalLength, uint64_t dimNum)
{
    if (dimNum == 2U && totalLength > RANK2_SMALL_MIN_ELEMS_PER_CORE && totalLength <= RANK2_SMALL_MAX_LENGTH) {
        return RANK2_SMALL_MIN_ELEMS_PER_CORE;
    }
    return MIN_ELEMS_PER_CORE;
}

static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    ErfTilingData tiling;
    const gert::StorageShape *inputShape = context->GetInputShape(0);
    const uint64_t totalLength = static_cast<uint64_t>(inputShape->GetOriginShape().GetShapeSize());
    const uint64_t dimNum = static_cast<uint64_t>(inputShape->GetStorageShape().GetDimNum());

    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint32_t coreNum = static_cast<uint32_t>(ascendcPlatform.GetCoreNumAiv());
    if (coreNum == 0U) {
        coreNum = 8U;
    }

    uint32_t blockDim = 1U;
    if (totalLength > 0U) {
        const uint64_t dataBlockCount = CeilDiv(totalLength, ALIGN_NUM);
        const uint64_t coreByWorkload = CeilDiv(totalLength, GetElemsPerCore(totalLength, dimNum));
        uint64_t wantedCoreNum = coreByWorkload < dataBlockCount ? coreByWorkload : dataBlockCount;
        wantedCoreNum = wantedCoreNum < coreNum ? wantedCoreNum : coreNum;
        blockDim = static_cast<uint32_t>(wantedCoreNum);
        if (blockDim == 0U) {
            blockDim = 1U;
        }
    }

    tiling.set_totalLength(static_cast<uint32_t>(totalLength));
    tiling.set_tileLength(DEFAULT_TILE_LENGTH);
    tiling.set_blockDim(blockDim);

    tiling.SaveToBuffer(context->GetRawTilingData()->GetData(), context->GetRawTilingData()->GetCapacity());
    context->GetRawTilingData()->SetDataSize(tiling.GetDataSize());

    context->SetBlockDim(blockDim);

    size_t *currentWorkspace = context->GetWorkspaceSizes(1);
    currentWorkspace[0] = 0;
    return ge::GRAPH_SUCCESS;
}
} // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext *context)
{
    const gert::Shape *xShape = context->GetInputShape(0);
    gert::Shape *yShape = context->GetOutputShape(0);
    *yShape = *xShape;
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus InferDataType(gert::InferDataTypeContext *context)
{
    context->SetOutputDataType(0, context->GetInputDataType(0));
    return ge::GRAPH_SUCCESS;
}
} // namespace ge

namespace ops {
class Erf : public OpDef {
public:
    explicit Erf(const char *name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND});
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND});

        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore()
            .SetTiling(optiling::TilingFunc)
            .AddConfig("ascend910")
            .AddConfig("ascend310p")
            .AddConfig("ascend310b")
            .AddConfig("ascend910b")
            .AddConfig("ascend910_93");
    }
};

OP_ADD(Erf);
} // namespace ops
