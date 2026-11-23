// Self-test for the flush injector.
// produce() writes a buffer of half the L2 size; consume() then reads it.
// With L2FLUSH_MODE=off, consume() should hit in L2; with L2FLUSH_MODE=on it
// must read from DRAM, so its duration should rise clearly. control() reads a
// buffer it never shares with another kernel, so flushing should barely change it.

#include <cstdio>
#include <cuda_runtime.h>

__global__ void produce(float* a, size_t n)
{
    for (size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x; i < n;
         i += (size_t)gridDim.x * blockDim.x)
        a[i] = (float)i;
}

__global__ void consume(const float* a, size_t n, float* out)
{
    float s = 0.f;
    for (size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x; i < n;
         i += (size_t)gridDim.x * blockDim.x)
        s += a[i];
    if (s == -1.f) *out = s;
}

__global__ void control(const float* b, size_t n, float* out)
{
    float s = 0.f;
    for (size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x; i < n;
         i += (size_t)gridDim.x * blockDim.x)
        s += b[i] * 2.f;
    if (s == -1.f) *out = s;
}

int main()
{
    int dev = 0, l2 = 0, sms = 0;
    cudaGetDevice(&dev);
    cudaDeviceGetAttribute(&l2, cudaDevAttrL2CacheSize, dev);
    cudaDeviceGetAttribute(&sms, cudaDevAttrMultiProcessorCount, dev);
    const size_t n = (size_t)l2 / 2 / sizeof(float);
    // control buffer is 8x L2, so it streams from DRAM whether flushed or not
    const size_t nc = (size_t)l2 * 8 / sizeof(float);

    float *a, *b, *out;
    cudaMalloc(&a, n * sizeof(float));
    cudaMalloc(&b, nc * sizeof(float));
    cudaMalloc(&out, sizeof(float));
    cudaMemset(b, 0, nc * sizeof(float));

    const int grid = sms * 4, block = 256, iters = 50;
    for (int it = 0; it < iters; ++it) {
        produce<<<grid, block>>>(a, n);
        consume<<<grid, block>>>(a, n, out);
        control<<<grid, block>>>(b, nc, out);
    }
    cudaError_t e = cudaDeviceSynchronize();
    printf("reuse_test: L2=%d B, shared buffer=%zu B, %d iterations: %s\n", l2,
           n * sizeof(float), iters, cudaGetErrorString(e));
    return e != cudaSuccess;
}
