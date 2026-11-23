// L2 flush kernel: evicts the application's data from L2 by streaming reads
// over a device buffer larger than L2 (size chosen by the injection library).
//
// - Reads only: the buffer's lines enter L2 clean, so the next application
//   kernel does not pay write-backs caused by the flush itself. Dirty lines the
//   application left behind are written back during the flush, not during the
//   next kernel.
// - __ldcg = cache-global load: allocates in L2, bypasses L1.
// - One 16-byte load per 32-byte sector (L2 tracks residency per sector), so
//   every sector of the buffer is brought into L2.
// - The XOR result is stored only if it equals an impossible value (buffer is
//   zeroed), which keeps the loads from being eliminated as dead code.

#include <cstdint>

extern "C" __global__ void l2flush_read(const uint4* __restrict__ buf,
                                        unsigned long long n_sectors,
                                        unsigned int* sink)
{
    unsigned int acc = 0;
    const unsigned long long stride = (unsigned long long)gridDim.x * blockDim.x;
    for (unsigned long long i = (unsigned long long)blockIdx.x * blockDim.x + threadIdx.x;
         i < n_sectors; i += stride) {
        const uint4 v = __ldcg(buf + 2 * i);   // 2 x uint4 = one 32 B sector
        acc ^= v.x ^ v.y ^ v.z ^ v.w;
    }
    if (acc == 0x9E3779B9u) *sink = acc;
}
