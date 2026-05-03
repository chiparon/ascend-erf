#include "erf_tiling.h"
#include "kernel_operator.h"

constexpr uint32_t BUFFER_NUM = 2;
constexpr uint32_t FLOATS_PER_BLOCK = 8;

constexpr float ERF_C0 = 1.128379226f;
constexpr float ERF_C1 = -0.375934571f;
constexpr float ERF_C2 = 0.1121195704f;
constexpr float ERF_C3 = -0.02589662001f;
constexpr float ERF_C4 = 0.004558383953f;
constexpr float ERF_C5 = -0.0005857336801f;
constexpr float ERF_C6 = 0.00005090361083f;
constexpr float ERF_C7 = -0.000002632685209f;
constexpr float ERF_C8 = 0.00000006051555346f;

__aicore__ inline uint32_t AlignUp(uint32_t value, uint32_t align)
{
    return (value + align - 1U) / align * align;
}

class KernelErfPolyFast {
public:
    __aicore__ inline KernelErfPolyFast() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, uint32_t totalLength, uint32_t tileLength)
    {
        this->tileLength = tileLength;

        const uint32_t blockNum = AscendC::GetBlockNum();
        const uint32_t blockIdx = AscendC::GetBlockIdx();
        const uint64_t totalBlockCount =
            (static_cast<uint64_t>(totalLength) + FLOATS_PER_BLOCK - 1U) / FLOATS_PER_BLOCK;
        const uint64_t baseBlockCount = totalBlockCount / blockNum;
        const uint64_t remainBlockCount = totalBlockCount % blockNum;

        uint64_t localBlockCount = 0;
        uint64_t localBlockOffset = 0;
        if (blockIdx < remainBlockCount) {
            localBlockCount = baseBlockCount + 1U;
            localBlockOffset = static_cast<uint64_t>(blockIdx) * localBlockCount;
        } else {
            localBlockCount = baseBlockCount;
            localBlockOffset = remainBlockCount * (baseBlockCount + 1U) +
                               static_cast<uint64_t>(blockIdx - remainBlockCount) * baseBlockCount;
        }

        this->blockOffset = localBlockOffset * FLOATS_PER_BLOCK;
        const uint64_t blockEnd = (localBlockOffset + localBlockCount) * FLOATS_PER_BLOCK;
        if (this->blockOffset >= totalLength || localBlockCount == 0U) {
            this->blockLength = 0;
        } else if (blockEnd > totalLength) {
            this->blockLength = totalLength - this->blockOffset;
        } else {
            this->blockLength = localBlockCount * FLOATS_PER_BLOCK;
        }

        this->tileNum = this->blockLength / this->tileLength;
        this->lastTileLength = static_cast<uint32_t>(this->blockLength % this->tileLength);

        xGm.SetGlobalBuffer((__gm__ float *)x + this->blockOffset, this->blockLength);
        yGm.SetGlobalBuffer((__gm__ float *)y + this->blockOffset, this->blockLength);

        pipe.InitBuffer(inQueueX, BUFFER_NUM, this->tileLength * sizeof(float));
        pipe.InitBuffer(outQueueY, BUFFER_NUM, this->tileLength * sizeof(float));
        pipe.InitBuffer(tmpBuffer, this->tileLength * sizeof(float));
    }

    __aicore__ inline void Process()
    {
        for (uint64_t i = 0; i < this->tileNum; ++i) {
            CopyIn(i, this->tileLength);
            Compute(this->tileLength);
            CopyOut(i, this->tileLength);
        }

        if (this->lastTileLength > 0U) {
            CopyIn(this->tileNum, this->lastTileLength);
            Compute(this->lastTileLength);
            CopyOut(this->tileNum, this->lastTileLength);
        }
    }

private:
    __aicore__ inline void CopyIn(uint64_t progress, uint32_t length)
    {
        AscendC::LocalTensor<float> xLocal = inQueueX.AllocTensor<float>();
        const uint64_t offset = progress * this->tileLength;
        if ((((this->blockOffset + offset) & 7U) == 0U) && ((length & 7U) == 0U)) {
            AscendC::DataCopy(xLocal, xGm[offset], length);
        } else {
            AscendC::DataCopyExtParams copyParams{1, static_cast<uint32_t>(length * sizeof(float)), 0, 0, 0};
            AscendC::DataCopyPadExtParams<float> padParams{false, 0, 0, 0};
            AscendC::DataCopyPad(xLocal, xGm[offset], copyParams, padParams);
        }
        inQueueX.EnQue(xLocal);
    }

    __aicore__ inline void HornerStep(const AscendC::LocalTensor<float> &poly,
                                      const AscendC::LocalTensor<float> &square,
                                      float coeff, uint32_t length)
    {
        AscendC::Mul(poly, poly, square, length);
        AscendC::Adds(poly, poly, coeff, length);
    }

    __aicore__ inline void Compute(uint32_t length)
    {
        AscendC::LocalTensor<float> xLocal = inQueueX.DeQue<float>();
        AscendC::LocalTensor<float> yLocal = outQueueY.AllocTensor<float>();
        const uint32_t calcLength = AlignUp(length, FLOATS_PER_BLOCK);
        AscendC::LocalTensor<float> squareLocal = tmpBuffer.Get<float>();

        AscendC::Mul(squareLocal, xLocal, xLocal, calcLength);

        AscendC::Duplicate(yLocal, ERF_C8, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C7, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C6, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C5, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C4, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C3, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C2, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C1, calcLength);
        HornerStep(yLocal, squareLocal, ERF_C0, calcLength);

        AscendC::Mul(yLocal, yLocal, xLocal, calcLength);

        AscendC::Mins(yLocal, yLocal, 1.0f, calcLength);
        AscendC::Maxs(yLocal, yLocal, -1.0f, calcLength);

        outQueueY.EnQue<float>(yLocal);
        inQueueX.FreeTensor(xLocal);
    }

    __aicore__ inline void CopyOut(uint64_t progress, uint32_t length)
    {
        AscendC::LocalTensor<float> yLocal = outQueueY.DeQue<float>();
        const uint64_t offset = progress * this->tileLength;
        if ((((this->blockOffset + offset) & 7U) == 0U) && ((length & 7U) == 0U)) {
            AscendC::DataCopy(yGm[offset], yLocal, length);
        } else {
            AscendC::DataCopyExtParams copyParams{1, static_cast<uint32_t>(length * sizeof(float)), 0, 0, 0};
            AscendC::DataCopyPad(yGm[offset], yLocal, copyParams);
        }
        outQueueY.FreeTensor(yLocal);
    }

private:
    AscendC::TPipe pipe;
    AscendC::TQue<AscendC::TPosition::VECIN, BUFFER_NUM> inQueueX;
    AscendC::TQue<AscendC::TPosition::VECOUT, BUFFER_NUM> outQueueY;
    AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuffer;
    AscendC::GlobalTensor<float> xGm;
    AscendC::GlobalTensor<float> yGm;

    uint64_t blockOffset = 0;
    uint64_t blockLength = 0;
    uint64_t tileNum = 0;
    uint32_t tileLength = 0;
    uint32_t lastTileLength = 0;
};

__aicore__ inline void RunErf(GM_ADDR x, GM_ADDR y, uint32_t totalLength, uint32_t tileLength)
{
    if (totalLength == 0U) {
        return;
    }

    KernelErfPolyFast op;
    op.Init(x, y, totalLength, tileLength);
    op.Process();
}

extern "C" __global__ __aicore__ void erf(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    GET_TILING_DATA(tilingData, tiling);
    RunErf(x, y, tilingData.totalLength, tilingData.tileLength);
}

#ifndef ASCENDC_CPU_DEBUG
void erf_do(uint32_t blockDim, void *l2ctrl, void *stream, uint8_t *x, uint8_t *y, uint8_t *workspace, uint8_t *tiling)
{
    erf<<<blockDim, l2ctrl, stream>>>(x, y, workspace, tiling);
}
#endif
