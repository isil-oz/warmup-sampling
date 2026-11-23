// CUPTI injection library: optionally flushes L2 before every kernel launch and
// records every application kernel's GPU start/end time.
//
// Loaded by the CUDA driver at cuInit through CUDA_INJECTION64_PATH, so it sees
// launches from the runtime API, cuBLAS/cuDNN and the driver API alike (the
// driver-level CUPTI callbacks fire however the launch entry point was obtained).
//
// Environment:
//   L2FLUSH_MODE   = on | off   on : launch the flush kernel before every kernel
//                               off: record timings only (the warm baseline run;
//                                    same tooling overhead as the flushed run)
//   L2FLUSH_OUT    = path       output TSV (default: l2flush_<pid>.tsv)
//   L2FLUSH_FACTOR = float      flush buffer size as a multiple of L2 (default 2)
//
// The flush kernel is launched on the same stream as the application kernel,
// immediately before it, so stream order guarantees the flush finishes first.
// Not flushed (counted and reported): launches into a stream being captured,
// and kernels launched as part of CUDA graphs (cuGraphLaunch).

#include <cuda.h>
#include <cupti.h>   // also includes generated_cuda_meta.h (launch param structs)

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <unistd.h>
#include <unordered_map>

// PTX of l2flush_kernel.cu, embedded at build time and JIT-compiled by the
// driver for whatever GPU the application runs on.
asm(".section .rodata\n"
    ".global l2flush_ptx\n"
    ".type l2flush_ptx, @object\n"
    ".balign 16\n"
    "l2flush_ptx:\n"
    ".incbin \"l2flush_kernel.ptx\"\n"
    ".byte 0\n"
    ".previous\n");
extern "C" const char l2flush_ptx[];

static const char* kFlushKernelName = "l2flush_read";

namespace {

struct CtxState {
    bool ok = false;
    CUfunction fn = nullptr;
    CUdeviceptr buf = 0, sink = 0;
    unsigned long long n_sectors = 0;
    unsigned grid = 0, block = 256;
    int l2_bytes = 0;
};

std::mutex g_ctx_mu;
std::unordered_map<CUcontext, CtxState> g_ctx;

std::mutex g_out_mu;
FILE* g_out = nullptr;

bool g_flush = false;
double g_factor = 2.0;
CUpti_SubscriberHandle g_sub;

std::atomic<unsigned long long> n_launch{0}, n_flushed{0}, n_skip_capture{0},
    n_skip_error{0}, n_graph_launch{0}, n_records{0}, n_graph_kernels{0};

thread_local bool t_inside = false;   // guards against our own launch re-entering

#define CU_TRY(call)                                                            \
    do {                                                                        \
        CUresult r_ = (call);                                                   \
        if (r_ != CUDA_SUCCESS) {                                               \
            const char* m_ = nullptr;                                           \
            cuGetErrorString(r_, &m_);                                          \
            fprintf(stderr, "[l2flush] %s failed: %s\n", #call, m_ ? m_ : "?"); \
            return false;                                                       \
        }                                                                       \
    } while (0)

// One-time setup per context: load the flush kernel, allocate a zeroed buffer.
bool init_ctx(CUcontext ctx, CtxState& s)
{
    CUdevice dev;
    CU_TRY(cuCtxGetDevice(&dev));
    int sms = 0;
    CU_TRY(cuDeviceGetAttribute(&s.l2_bytes, CU_DEVICE_ATTRIBUTE_L2_CACHE_SIZE, dev));
    CU_TRY(cuDeviceGetAttribute(&sms, CU_DEVICE_ATTRIBUTE_MULTIPROCESSOR_COUNT, dev));

    size_t bytes = (size_t)(s.l2_bytes * g_factor);
    bytes = (bytes + 31) & ~(size_t)31;               // whole 32 B sectors
    s.n_sectors = bytes / 32;
    s.grid = (unsigned)sms * 8;

    CUmodule mod;
    CU_TRY(cuModuleLoadData(&mod, l2flush_ptx));
    CU_TRY(cuModuleGetFunction(&s.fn, mod, kFlushKernelName));
    CU_TRY(cuMemAlloc(&s.buf, bytes));
    CU_TRY(cuMemAlloc(&s.sink, sizeof(unsigned)));
    CU_TRY(cuMemsetD8(s.buf, 0, bytes));
    CU_TRY(cuCtxSynchronize());

    fprintf(stderr, "[l2flush] context %p: L2 %d B, flush buffer %zu B, grid %u x %u\n",
            (void*)ctx, s.l2_bytes, bytes, s.grid, s.block);
    return true;
}

CtxState* get_ctx(CUcontext ctx)
{
    std::lock_guard<std::mutex> lk(g_ctx_mu);
    auto it = g_ctx.find(ctx);
    if (it != g_ctx.end()) return &it->second;
    CtxState& s = g_ctx[ctx];
    s.ok = init_ctx(ctx, s);
    if (!s.ok) fprintf(stderr, "[l2flush] flushing disabled for context %p\n", (void*)ctx);
    return &s;
}

void flush_before(CUcontext ctx, CUstream stream, bool per_thread)
{
    if (per_thread && stream == nullptr) stream = CU_STREAM_PER_THREAD;

    CUstreamCaptureStatus st;
    CUresult r = cuStreamIsCapturing(stream, &st);
    if (r != CUDA_SUCCESS) { n_skip_error++; return; }   // e.g. implicit capture
    if (st != CU_STREAM_CAPTURE_STATUS_NONE) { n_skip_capture++; return; }

    CtxState* s = get_ctx(ctx);
    if (!s->ok) { n_skip_error++; return; }

    void* args[] = {&s->buf, &s->n_sectors, &s->sink};
    if (cuLaunchKernel(s->fn, s->grid, 1, 1, s->block, 1, 1, 0, stream, args, nullptr) ==
        CUDA_SUCCESS)
        n_flushed++;
    else
        n_skip_error++;
}

void CUPTIAPI on_driver_api(void*, CUpti_CallbackDomain, CUpti_CallbackId cbid,
                            const void* data)
{
    const auto* cb = static_cast<const CUpti_CallbackData*>(data);
    if (cb->callbackSite != CUPTI_API_ENTER || t_inside) return;

    CUstream stream = nullptr;
    bool per_thread = false;
    const void* p = cb->functionParams;
    switch (cbid) {
    case CUPTI_DRIVER_TRACE_CBID_cuLaunchKernel:
        stream = static_cast<const cuLaunchKernel_params*>(p)->hStream; break;
    case CUPTI_DRIVER_TRACE_CBID_cuLaunchKernel_ptsz:
        stream = static_cast<const cuLaunchKernel_ptsz_params*>(p)->hStream;
        per_thread = true; break;
    case CUPTI_DRIVER_TRACE_CBID_cuLaunchKernelEx:
        stream = static_cast<const cuLaunchKernelEx_params*>(p)->config->hStream; break;
    case CUPTI_DRIVER_TRACE_CBID_cuLaunchKernelEx_ptsz:
        stream = static_cast<const cuLaunchKernelEx_ptsz_params*>(p)->config->hStream;
        per_thread = true; break;
    case CUPTI_DRIVER_TRACE_CBID_cuLaunchCooperativeKernel:
        stream = static_cast<const cuLaunchCooperativeKernel_params*>(p)->hStream; break;
    case CUPTI_DRIVER_TRACE_CBID_cuLaunchCooperativeKernel_ptsz:
        stream = static_cast<const cuLaunchCooperativeKernel_ptsz_params*>(p)->hStream;
        per_thread = true; break;
    case CUPTI_DRIVER_TRACE_CBID_cuGraphLaunch:
    case CUPTI_DRIVER_TRACE_CBID_cuGraphLaunch_ptsz:
        n_graph_launch++; return;
    default:
        return;
    }

    n_launch++;
    if (!g_flush) return;
    t_inside = true;
    flush_before(cb->context, stream, per_thread);
    t_inside = false;
}

// ---- Activity records: GPU timestamps of every kernel ----

constexpr size_t kBufSize = 8 << 20;

void CUPTIAPI buffer_requested(uint8_t** buf, size_t* size, size_t* max_records)
{
    *buf = static_cast<uint8_t*>(aligned_alloc(8, kBufSize));
    *size = kBufSize;
    *max_records = 0;
}

void CUPTIAPI buffer_completed(CUcontext, uint32_t, uint8_t* buf, size_t, size_t valid)
{
    CUpti_Activity* rec = nullptr;
    std::lock_guard<std::mutex> lk(g_out_mu);
    while (cuptiActivityGetNextRecord(buf, valid, &rec) == CUPTI_SUCCESS) {
        if (rec->kind != CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) continue;
        const auto* k = reinterpret_cast<const CUpti_ActivityKernel9*>(rec);
        if (k->name && strcmp(k->name, kFlushKernelName) == 0) continue;
        n_records++;
        if (k->graphId != 0) n_graph_kernels++;
        fprintf(g_out, "%u\t%llu\t%llu\t%u\t%u\t%u\t%d,%d,%d\t%d,%d,%d\t%u\t%s\n",
                k->correlationId, (unsigned long long)k->start, (unsigned long long)k->end,
                k->deviceId, k->contextId, k->streamId, k->gridX, k->gridY, k->gridZ,
                k->blockX, k->blockY, k->blockZ, k->graphId, k->name ? k->name : "?");
    }
    size_t dropped = 0;
    cuptiActivityGetNumDroppedRecords(nullptr, 0, &dropped);
    if (dropped) fprintf(stderr, "[l2flush] WARNING: %zu activity records dropped\n", dropped);
    free(buf);
}

void finish()
{
    cuptiActivityFlushAll(1);
    {
        std::lock_guard<std::mutex> lk(g_out_mu);
        if (g_out) { fclose(g_out); g_out = nullptr; }
    }
    fprintf(stderr,
            "[l2flush] mode=%s launches=%llu flushed=%llu skipped(capture)=%llu "
            "skipped(error)=%llu graph_launches=%llu kernel_records=%llu graph_kernels=%llu\n",
            g_flush ? "on" : "off", n_launch.load(), n_flushed.load(), n_skip_capture.load(),
            n_skip_error.load(), n_graph_launch.load(), n_records.load(),
            n_graph_kernels.load());
    if (n_graph_launch)
        fprintf(stderr, "[l2flush] WARNING: kernels inside CUDA graphs are timed but NOT "
                        "flushed; disable graphs for this measurement\n");
}

#define CUPTI_TRY(call)                                                      \
    do {                                                                     \
        CUptiResult r_ = (call);                                             \
        if (r_ != CUPTI_SUCCESS) {                                           \
            const char* m_ = nullptr;                                        \
            cuptiGetResultString(r_, &m_);                                   \
            fprintf(stderr, "[l2flush] %s failed: %s\n", #call, m_ ? m_ : "?"); \
            return 0;                                                        \
        }                                                                    \
    } while (0)

}  // namespace

extern "C" __attribute__((visibility("default"))) int InitializeInjection(void)
{
    static bool done = false;
    if (done) return 1;
    done = true;

    const char* mode = getenv("L2FLUSH_MODE");
    if (!mode || (strcmp(mode, "on") && strcmp(mode, "off"))) {
        fprintf(stderr, "[l2flush] L2FLUSH_MODE must be 'on' or 'off'; using 'off'\n");
        mode = "off";
    }
    g_flush = strcmp(mode, "on") == 0;
    if (const char* f = getenv("L2FLUSH_FACTOR")) g_factor = atof(f);
    if (g_factor < 1.0) g_factor = 2.0;

    std::string path = getenv("L2FLUSH_OUT") ? getenv("L2FLUSH_OUT")
                                             : "l2flush_" + std::to_string(getpid()) + ".tsv";
    g_out = fopen(path.c_str(), "w");
    if (!g_out) { perror("[l2flush] cannot open output"); return 0; }
    fprintf(g_out, "# l2flush mode=%s factor=%.2f\n", mode, g_factor);
    fprintf(g_out, "corr_id\tstart_ns\tend_ns\tdevice\tcontext\tstream\tgrid\tblock\tgraph_id\tname\n");

    CUPTI_TRY(cuptiSubscribe(&g_sub, (CUpti_CallbackFunc)on_driver_api, nullptr));
    const CUpti_CallbackId ids[] = {
        CUPTI_DRIVER_TRACE_CBID_cuLaunchKernel, CUPTI_DRIVER_TRACE_CBID_cuLaunchKernel_ptsz,
        CUPTI_DRIVER_TRACE_CBID_cuLaunchKernelEx, CUPTI_DRIVER_TRACE_CBID_cuLaunchKernelEx_ptsz,
        CUPTI_DRIVER_TRACE_CBID_cuLaunchCooperativeKernel,
        CUPTI_DRIVER_TRACE_CBID_cuLaunchCooperativeKernel_ptsz,
        CUPTI_DRIVER_TRACE_CBID_cuGraphLaunch, CUPTI_DRIVER_TRACE_CBID_cuGraphLaunch_ptsz};
    for (CUpti_CallbackId id : ids)
        CUPTI_TRY(cuptiEnableCallback(1, g_sub, CUPTI_CB_DOMAIN_DRIVER_API, id));

    CUPTI_TRY(cuptiActivityRegisterCallbacks(buffer_requested, buffer_completed));
    // CONCURRENT_KERNEL keeps kernel concurrency as in the application
    // (CUPTI_ACTIVITY_KIND_KERNEL would serialize all kernels).
    CUPTI_TRY(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL));

    atexit(finish);
    fprintf(stderr, "[l2flush] injected: mode=%s factor=%.2f out=%s\n", mode, g_factor,
            path.c_str());
    return 1;
}
