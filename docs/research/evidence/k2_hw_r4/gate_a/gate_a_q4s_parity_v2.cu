#include "strata/core/expert_cache.hpp"
#include "strata/core/expert_source.hpp"
#include "strata/core/q4s_header.hpp"
#include "strata/core/remote_experts.hpp"
#include "strata/kernels/cpu/expert_layout.hpp"
#include "strata/kernels/cpu/native_expert.hpp"
#include "strata/kernels/q4s_expert.hpp"

#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <utility>
#include <vector>

#define CUDA_CHECK(call) do {                                                        \
    cudaError_t err__ = (call);                                                      \
    if (err__ != cudaSuccess) {                                                      \
        std::fprintf(stderr, "CUDA error at %s:%d: %s\n", __FILE__, __LINE__,        \
                     cudaGetErrorString(err__));                                     \
        return false;                                                                \
    }                                                                                \
} while (0)

static uint32_t ulp_diff(float a, float b) {
    if (std::isnan(a) || std::isnan(b)) return 0xFFFFFFFFu;
    if (a == 0.0f && b == 0.0f) return 0;
    uint32_t ua = 0, ub = 0;
    std::memcpy(&ua, &a, 4);
    std::memcpy(&ub, &b, 4);
    const int32_t ia = (ua & 0x80000000u) ? static_cast<int32_t>(0x80000000u - ua) : static_cast<int32_t>(ua);
    const int32_t ib = (ub & 0x80000000u) ? static_cast<int32_t>(0x80000000u - ub) : static_cast<int32_t>(ub);
    return static_cast<uint32_t>(ia > ib ? (ia - ib) : (ib - ia));
}

struct ParityStats {
    double max_abs = 0.0;
    double max_rel = 0.0;
    uint32_t max_ulp = 0;
    int nan_inf = 0;
};

static ParityStats compare_arrays(const std::vector<float>& got, const std::vector<float>& ref) {
    ParityStats st;
    for (size_t i = 0; i < got.size(); ++i) {
        if (!std::isfinite(got[i]) || !std::isfinite(ref[i])) {
            ++st.nan_inf;
            continue;
        }
        double d = std::fabs((double) got[i] - (double) ref[i]);
        double denom = std::max(1e-12, std::fabs((double) ref[i]));
        double r = d / denom;
        if (d > st.max_abs) st.max_abs = d;
        if (r > st.max_rel) st.max_rel = r;
        uint32_t u = ulp_diff(got[i], ref[i]);
        if (u > st.max_ulp) st.max_ulp = u;
    }
    return st;
}

static bool run_on_device(int dev, const strata::kernels::cpu::ExpertLayout& lay,
                          strata::core::Q4sExpertSource& src,
                          const std::vector<int>& experts_to_test,
                          const std::vector<float>& h_x,
                          const std::vector<float>& h_x_rot,
                          int n_tok,
                          std::vector<float>& gpu_out,
                          cudaDeviceProp& prop_out) {
    CUDA_CHECK(cudaSetDevice(dev));
    CUDA_CHECK(cudaGetDeviceProperties(&prop_out, dev));
    if (!strata::kernels::q4s_init(dev)) {
        std::fprintf(stderr, "DEV %d (%s): q4s_init failed\n", dev, prop_out.name);
        return false;
    }

    const int64_t H = strata::kernels::cpu::H;
    const int64_t FF = strata::kernels::cpu::FF;
    const int n_groups = (int) experts_to_test.size();
    const int n_entries = n_groups * 2;

    std::vector<int32_t> h_start(n_groups + 1);
    std::vector<int32_t> h_dst(n_entries);
    std::vector<int32_t> h_tok(n_entries);
    std::vector<unsigned long long> h_ptr(n_groups, 0);
    std::vector<void*> d_blobs;

    for (int g = 0; g < n_groups; ++g) {
        int ex = experts_to_test[g];
        const uint8_t* blob = src.blob(0, ex);
        size_t bbytes = lay.blob_bytes(0, ex);
        void* d_b = nullptr;
        CUDA_CHECK(cudaMalloc(&d_b, bbytes));
        CUDA_CHECK(cudaMemcpy(d_b, blob, bbytes, cudaMemcpyHostToDevice));
        d_blobs.push_back(d_b);
        h_ptr[g] = reinterpret_cast<unsigned long long>(d_b);
        h_start[g] = g * 2;
        for (int k = 0; k < 2; ++k) {
            int e = g * 2 + k;
            h_dst[e] = e;
            h_tok[e] = (g + k) % n_tok;
        }
    }
    h_start[n_groups] = n_entries;

    float *d_x = nullptr, *d_xr = nullptr, *d_out = nullptr;
    unsigned long long* d_ptr = nullptr;
    int32_t *d_start = nullptr, *d_dst = nullptr, *d_tok = nullptr;
    void* d_scratch = nullptr;
    size_t scratch_bytes = strata::kernels::q4s_expert_scratch_bytes(n_entries, FF);

    CUDA_CHECK(cudaMalloc(&d_x, n_tok * H * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&d_xr, n_tok * H * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&d_out, n_entries * H * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&d_ptr, n_groups * sizeof(unsigned long long)));
    CUDA_CHECK(cudaMalloc(&d_start, (n_groups + 1) * sizeof(int32_t)));
    CUDA_CHECK(cudaMalloc(&d_dst, n_entries * sizeof(int32_t)));
    CUDA_CHECK(cudaMalloc(&d_tok, n_entries * sizeof(int32_t)));
    CUDA_CHECK(cudaMalloc(&d_scratch, scratch_bytes));
    CUDA_CHECK(cudaMemset(d_scratch, 0, scratch_bytes));
    CUDA_CHECK(cudaMemset(d_out, 0, n_entries * H * sizeof(float)));

    CUDA_CHECK(cudaMemcpy(d_x, h_x.data(), n_tok * H * sizeof(float), cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_ptr, h_ptr.data(), n_groups * sizeof(unsigned long long), cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_start, h_start.data(), (n_groups + 1) * sizeof(int32_t), cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_dst, h_dst.data(), n_entries * sizeof(int32_t), cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_tok, h_tok.data(), n_entries * sizeof(int32_t), cudaMemcpyHostToDevice));

    strata::kernels::q4s_fwht128(d_x, d_xr, n_tok, (int) H, nullptr);
    CUDA_CHECK(cudaGetLastError());
    strata::kernels::q4s_expert_grouped(
        d_ptr, d_start, nullptr, d_dst, d_tok,
        n_groups, n_entries, d_xr, d_scratch, d_out,
        (int) H, (int) FF, nullptr);
    CUDA_CHECK(cudaGetLastError());
    CUDA_CHECK(cudaDeviceSynchronize());

    gpu_out.assign(n_entries * H, 0.0f);
    CUDA_CHECK(cudaMemcpy(gpu_out.data(), d_out, n_entries * H * sizeof(float), cudaMemcpyDeviceToHost));

    for (void* p : d_blobs) cudaFree(p);
    cudaFree(d_x); cudaFree(d_xr); cudaFree(d_out); cudaFree(d_ptr);
    cudaFree(d_start); cudaFree(d_dst); cudaFree(d_tok); cudaFree(d_scratch);
    return true;
}

int main() {
    std::string err;
    if (!strata::kernels::cpu::expert_layout_load("/data/strata/models/qwen4-35b-a3b/main/compact/pack", 40, 256, err)) {
        std::fprintf(stderr, "expert_layout_load failed: %s\n", err.c_str());
        return 1;
    }
    const auto& lay = strata::kernels::cpu::expert_layout();
    strata::core::Q4sExpertSource src;
    if (!src.open("/data/strata/models/qwen4-35b-a3b/Qwen4-35B-A3B-Compact.strata", lay, err)) {
        std::fprintf(stderr, "Q4sExpertSource open failed: %s\n", err.c_str());
        return 1;
    }

    std::vector<int> picked;
    bool seen_code[16] = {};
    for (int e = 0; e < 256; ++e) {
        const auto* hdr = reinterpret_cast<const strata::core::Q4sBlobHeader*>(src.blob(0, e));
        if (hdr && hdr->gu_code < 16 && !seen_code[hdr->gu_code]) {
            seen_code[hdr->gu_code] = true;
            picked.push_back(e);
            std::printf("Picked expert=%d gu_code=%u dn_code=%u sxd_off=%d\n", e, hdr->gu_code, hdr->dn_code, hdr->sxd_off);
        }
    }

    const int64_t H = strata::kernels::cpu::H;
    const int64_t FF = strata::kernels::cpu::FF;
    const int n_tok = 3;
    const int n_groups = (int) picked.size();
    const int n_entries = n_groups * 2;

    std::vector<float> h_x(n_tok * H);
    for (int i = 0; i < n_tok * H; ++i) {
        h_x[i] = 0.01f * std::sin((float) (i * 13 + 7));
    }
    std::vector<float> h_x_rot(n_tok * H);
    for (int t = 0; t < n_tok; ++t) {
        strata::kernels::cpu::q4s_rotate_act(h_x.data() + t * H, h_x_rot.data() + t * H, H);
    }

    // Exact CPU reference: q4s_gu_rows ALREADY outputs q4_swiglu(gate, up) / S_xd in FF floats.
    const auto& fmt = lay.fmt[0];
    std::vector<float> cpu_out(n_entries * H, 0.0f);
    for (int g = 0; g < n_groups; ++g) {
        int ex = picked[g];
        const uint8_t* blob = src.blob(0, ex);
        const auto* hdr = reinterpret_cast<const strata::core::Q4sBlobHeader*>(blob);
        const uint8_t* body = blob + strata::core::kQ4sHeaderBytes;
        for (int k = 0; k < 2; ++k) {
            int e = g * 2 + k;
            int tok_idx = (g + k) % n_tok;
            std::vector<float> h(FF), h_rot(FF);
            const void* act_ptrs[1] = {h_x_rot.data() + tok_idx * H};
            float* ff_ptrs[1] = {h.data()};
            strata::kernels::cpu::q4s_gu_rows(fmt, *hdr, body, act_ptrs, 1, ff_ptrs, 0, (int) FF);
            strata::kernels::cpu::q4s_rotate_act(h.data(), h_rot.data(), FF);
            const void* h_ptrs[1] = {h_rot.data()};
            float* out_ptrs[1] = {cpu_out.data() + e * H};
            strata::kernels::cpu::q4s_down_rows(fmt, *hdr, body, h_ptrs, 1, out_ptrs, 0, (int) H);
            if (g == 0 && k == 0) {
                std::printf("STAGE_SAMPLE g=0 e=0 h[0..2]=(%.6e,%.6e,%.6e) h_rot[0..2]=(%.6e,%.6e,%.6e) cpu_out[0..2]=(%.6e,%.6e,%.6e)\n",
                            h[0], h[1], h[2], h_rot[0], h_rot[1], h_rot[2],
                            cpu_out[0], cpu_out[1], cpu_out[2]);
            }
        }
    }

    std::vector<float> gpu0_out, gpu1_out;
    cudaDeviceProp p0{}, p1{};
    if (!run_on_device(0, lay, src, picked, h_x, h_x_rot, n_tok, gpu0_out, p0)) return 2;
    if (!run_on_device(1, lay, src, picked, h_x, h_x_rot, n_tok, gpu1_out, p1)) return 2;

    ParityStats st0 = compare_arrays(gpu0_out, cpu_out);
    ParityStats st1 = compare_arrays(gpu1_out, cpu_out);
    ParityStats st01 = compare_arrays(gpu1_out, gpu0_out);

    std::printf("GPU0_SAMPLE[0..2]=(%.6e,%.6e,%.6e) GPU1_SAMPLE[0..2]=(%.6e,%.6e,%.6e)\n",
                gpu0_out[0], gpu0_out[1], gpu0_out[2], gpu1_out[0], gpu1_out[1], gpu1_out[2]);
    std::printf("GPU0_VS_CPU dev=0 name=%s sm=%d%d max_abs=%.6e max_rel=%.6e max_ulp=%u nan_inf=%d\n",
                p0.name, p0.major, p0.minor, st0.max_abs, st0.max_rel, st0.max_ulp, st0.nan_inf);
    std::printf("GPU1_VS_CPU dev=1 name=%s sm=%d%d max_abs=%.6e max_rel=%.6e max_ulp=%u nan_inf=%d\n",
                p1.name, p1.major, p1.minor, st1.max_abs, st1.max_rel, st1.max_ulp, st1.nan_inf);
    std::printf("GPU1_VS_GPU0 max_abs=%.6e max_rel=%.6e max_ulp=%u nan_inf=%d\n",
                st01.max_abs, st01.max_rel, st01.max_ulp, st01.nan_inf);

    // Verify RemoteExperts begin()/finish() row mapping and output on CUDA1 (Quadro P5000)
    double free_gib = 0.0;
    if (!strata::core::RemoteExperts::preflight(1, free_gib, err)) {
        std::fprintf(stderr, "RemoteExperts::preflight failed: %s\n", err.c_str());
        return 3;
    }
    strata::core::ExpertCache primary_empty;
    std::vector<std::pair<int32_t, int32_t>> ranked;
    for (int ex : picked) ranked.emplace_back(0, ex);
    std::vector<uint8_t> claimed(40 * 256, 0);
    strata::core::RemoteExperts remote;
    if (!remote.open(1, (int) picked.size(), 40, 256, ranked, primary_empty, src, claimed, err, false)) {
        std::fprintf(stderr, "RemoteExperts::open failed: %s\n", err.c_str());
        return 3;
    }
    // Map n_tok=3, k=n_expert_used; print geometry for clarity
    const int64_t k = (int64_t) strata::core::kCompiledGeometry.n_expert_used;
    std::printf("REMOTE_EXPERTS_INIT k=%lld n_tok=%d\n", (long long) k, n_tok);
    std::vector<int32_t> ids(n_tok * k);
    std::vector<int32_t> kind(n_tok * k, -1);       // -1 = CPU candidate -> eligible for RemoteExperts
    std::vector<int32_t> primary_res(n_tok * k, -1); // -1 = not served on CUDA0
    for (int t = 0; t < n_tok; ++t) {
        for (int j = 0; j < k; ++j) {
            ids[t * k + j] = picked[j % n_groups];
        }
    }
    if (!remote.begin(0, h_x.data(), ids.data(), n_tok, k, kind.data(), primary_res.data(), err)) {
        std::fprintf(stderr, "RemoteExperts::begin failed: %s\n", err.c_str());
        return 3;
    }
    std::vector<float> remote_out(n_tok * k * H, 0.0f);
    if (!remote.finish(remote_out.data(), err)) {
        std::fprintf(stderr, "RemoteExperts::finish failed: %s\n", err.c_str());
        return 3;
    }
    // Compare remote_out rows matching our (g, k_i) entries against cpu_out
    std::vector<float> remote_matched(n_entries * H, 0.0f);
    int owned_count = 0;
    for (int t = 0; t < n_tok; ++t) {
        for (int j = 0; j < k; ++j) {
            if (remote.owns(t * k + j)) ++owned_count;
        }
    }
    for (int g = 0; g < n_groups; ++g) {
        for (int ki = 0; ki < 2; ++ki) {
            int e = g * 2 + ki;
            int tok_idx = (g + ki) % n_tok;
            std::memcpy(remote_matched.data() + e * H,
                        remote_out.data() + (tok_idx * k + g) * H,
                        H * sizeof(float));
        }
    }
    ParityStats st_rem_cpu = compare_arrays(remote_matched, cpu_out);
    ParityStats st_rem_gpu1 = compare_arrays(remote_matched, gpu1_out);
    std::printf("REMOTE_EXPERTS_CUDA1 resident=%lld owned=%d/%lld computed=%lld max_abs_vs_cpu=%.6e max_ulp_vs_cpu=%u max_abs_vs_gpu1=%.6e max_ulp_vs_gpu1=%u\n",
                (long long) remote.resident(), owned_count, (long long) (n_tok * k),
                (long long) remote.computed(), st_rem_cpu.max_abs, st_rem_cpu.max_ulp,
                st_rem_gpu1.max_abs, st_rem_gpu1.max_ulp);
    remote.close();

    bool pass = (st0.nan_inf == 0 && st1.nan_inf == 0 && st01.nan_inf == 0 &&
                 st01.max_ulp == 0 && st_rem_gpu1.max_ulp == 0 &&
                 st0.max_abs < 1e-4 && st1.max_abs < 1e-4 &&
                 owned_count == n_tok * k);
    return pass ? 0 : 4;
}
