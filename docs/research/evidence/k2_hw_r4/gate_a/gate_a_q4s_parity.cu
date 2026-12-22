#include "strata/core/expert_source.hpp"
#include "strata/core/q4s_header.hpp"
#include "strata/kernels/cpu/expert_layout.hpp"
#include "strata/kernels/cpu/native_expert.hpp"
#include "strata/kernels/q4s_expert.hpp"
#include "q4_codec.hpp"

#include <cuda_fp16.h>
#include <cuda_runtime.h>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

static bool run_on_device(int dev, const strata::kernels::cpu::ExpertLayout& lay,
                          strata::core::Q4sExpertSource& src,
                          const std::vector<int>& experts_to_test) {
    cudaDeviceProp prop{};
    if (cudaSetDevice(dev) != cudaSuccess || cudaGetDeviceProperties(&prop, dev) != cudaSuccess) {
        std::printf("DEV %d: failed to select\n", dev);
        return false;
    }
    if (!strata::kernels::q4s_init(dev)) {
        std::printf("DEV %d (%s): q4s_init failed\n", dev, prop.name);
        return false;
    }

    const int64_t H = strata::kernels::cpu::H;
    const int64_t FF = strata::kernels::cpu::FF;
    const int n_tok = 3;
    const int n_groups = (int) experts_to_test.size();
    const int n_entries = n_groups * 2;

    std::vector<float> h_x(n_tok * H);
    for (int i = 0; i < n_tok * H; ++i) {
        h_x[i] = 0.01f * std::sin((float) (i * 13 + 7));
    }

    std::vector<float> h_x_rot(n_tok * H);
    for (int t = 0; t < n_tok; ++t) {
        strata::kernels::cpu::q4s_rotate_act(h_x.data() + t * H, h_x_rot.data() + t * H, H);
    }

    const auto& fmt = lay.fmt[0];
    std::vector<float> cpu_out(n_entries * H, 0.0f);
    std::vector<int32_t> h_start(n_groups + 1);
    std::vector<int32_t> h_dst(n_entries);
    std::vector<int32_t> h_tok(n_entries);
    std::vector<unsigned long long> h_ptr(n_groups, 0);
    std::vector<void*> d_blobs;

    for (int g = 0; g < n_groups; ++g) {
        int ex = experts_to_test[g];
        const uint8_t* blob = src.blob(0, ex);
        size_t bbytes = lay.blob_bytes(0, ex);
        const auto* hdr = reinterpret_cast<const strata::core::Q4sBlobHeader*>(blob);
        const uint8_t* body = blob + strata::core::kQ4sHeaderBytes;
        const bool has_sxd = ((hdr->flags & strata::core::kQ4sFlagHasSxd) != 0) && (hdr->sxd_off >= 0);
        const __half* sxd = has_sxd ? reinterpret_cast<const __half*>(body + hdr->sxd_off) : nullptr;

        void* d_b = nullptr;
        if (cudaMalloc(&d_b, bbytes) != cudaSuccess || cudaMemcpy(d_b, blob, bbytes, cudaMemcpyHostToDevice) != cudaSuccess) {
            std::printf("DEV %d: blob alloc/copy failed\n", dev);
            return false;
        }
        d_blobs.push_back(d_b);
        h_ptr[g] = reinterpret_cast<unsigned long long>(d_b);
        h_start[g] = g * 2;

        for (int k = 0; k < 2; ++k) {
            int e = g * 2 + k;
            int tok_idx = (g + k) % n_tok;
            h_dst[e] = e;
            h_tok[e] = tok_idx;

            std::vector<float> ff(2 * FF, 0.0f);
            const void* act_ptrs[1] = {h_x_rot.data() + tok_idx * H};
            float* ff_ptrs[1] = {ff.data()};
            strata::kernels::cpu::q4s_gu_rows(fmt, *hdr, body, act_ptrs, 1, ff_ptrs, 0, (int) FF);

            std::vector<float> h_silu(FF);
            for (int r = 0; r < FF; ++r) {
                float v = strata::q4lite::q4_silu(ff[r]) * ff[FF + r];
                if (sxd != nullptr) {
                    v /= __half2float(sxd[r]);
                }
                h_silu[r] = v;
            }
            std::vector<float> h_silu_rot(FF);
            strata::kernels::cpu::q4s_rotate_act(h_silu.data(), h_silu_rot.data(), FF);

            const void* h_ptrs[1] = {h_silu_rot.data()};
            float* out_ptrs[1] = {cpu_out.data() + e * H};
            strata::kernels::cpu::q4s_down_rows(fmt, *hdr, body, h_ptrs, 1, out_ptrs, 0, (int) H);
        }
    }
    h_start[n_groups] = n_entries;

    float *d_x = nullptr, *d_xr = nullptr, *d_out = nullptr;
    unsigned long long* d_ptr = nullptr;
    int32_t *d_start = nullptr, *d_dst = nullptr, *d_tok = nullptr;
    void* d_scratch = nullptr;
    size_t scratch_bytes = strata::kernels::q4s_expert_scratch_bytes(n_entries, FF);

    cudaMalloc(&d_x, n_tok * H * sizeof(float));
    cudaMalloc(&d_xr, n_tok * H * sizeof(float));
    cudaMalloc(&d_out, n_entries * H * sizeof(float));
    cudaMalloc(&d_ptr, n_groups * sizeof(unsigned long long));
    cudaMalloc(&d_start, (n_groups + 1) * sizeof(int32_t));
    cudaMalloc(&d_dst, n_entries * sizeof(int32_t));
    cudaMalloc(&d_tok, n_entries * sizeof(int32_t));
    cudaMalloc(&d_scratch, scratch_bytes);

    cudaMemcpy(d_x, h_x.data(), n_tok * H * sizeof(float), cudaMemcpyHostToDevice);
    cudaMemcpy(d_ptr, h_ptr.data(), n_groups * sizeof(unsigned long long), cudaMemcpyHostToDevice);
    cudaMemcpy(d_start, h_start.data(), (n_groups + 1) * sizeof(int32_t), cudaMemcpyHostToDevice);
    cudaMemcpy(d_dst, h_dst.data(), n_entries * sizeof(int32_t), cudaMemcpyHostToDevice);
    cudaMemcpy(d_tok, h_tok.data(), n_entries * sizeof(int32_t), cudaMemcpyHostToDevice);

    strata::kernels::q4s_fwht128(d_x, d_xr, n_tok, (int) H, nullptr);
    strata::kernels::q4s_expert_grouped(
        d_ptr, d_start, nullptr, d_dst, d_tok,
        n_groups, n_entries, d_xr, d_scratch, d_out,
        (int) H, (int) FF, nullptr);
    cudaDeviceSynchronize();

    std::vector<float> gpu_out(n_entries * H, 0.0f);
    cudaMemcpy(gpu_out.data(), d_out, n_entries * H * sizeof(float), cudaMemcpyDeviceToHost);

    double max_abs = 0.0;
    int max_ulp = 0;
    int nan_inf = 0;
    for (size_t i = 0; i < gpu_out.size(); ++i) {
        if (!std::isfinite(gpu_out[i])) { ++nan_inf; continue; }
        double d = std::fabs((double) gpu_out[i] - (double) cpu_out[i]);
        if (d > max_abs) max_abs = d;
        int32_t a, b;
        std::memcpy(&a, &gpu_out[i], 4);
        std::memcpy(&b, &cpu_out[i], 4);
        int ulp = std::abs(a - b);
        if (ulp > max_ulp) max_ulp = ulp;
    }
    std::printf("GATE_A_PARITY dev=%d name=%s sm=%d%d groups=%d entries=%d max_abs_diff=%.6e max_ulp=%d nan_inf=%d\n",
                dev, prop.name, prop.major, prop.minor, n_groups, n_entries, max_abs, max_ulp, nan_inf);

    for (void* p : d_blobs) cudaFree(p);
    cudaFree(d_x); cudaFree(d_xr); cudaFree(d_out); cudaFree(d_ptr);
    cudaFree(d_start); cudaFree(d_dst); cudaFree(d_tok); cudaFree(d_scratch);
    return (nan_inf == 0 && max_abs < 1e-6);
}

int main() {
    std::string err;
    if (!strata::kernels::cpu::expert_layout_load("/data/strata/models/qwen4-35b-a3b/main/compact/pack", 40, 256, err)) {
        std::printf("expert_layout_load failed: %s\n", err.c_str());
        return 1;
    }
    const auto& lay = strata::kernels::cpu::expert_layout();
    strata::core::Q4sExpertSource src;
    if (!src.open("/data/strata/models/qwen4-35b-a3b/Qwen4-35B-A3B-Compact.strata", lay, err)) {
        std::printf("Q4sExpertSource open failed: %s\n", err.c_str());
        return 1;
    }
    std::vector<int> picked;
    bool seen_code[16] = {};
    for (int e = 0; e < 256; ++e) {
        const auto* hdr = reinterpret_cast<const strata::core::Q4sBlobHeader*>(src.blob(0, e));
        if (hdr && hdr->gu_code < 16 && !seen_code[hdr->gu_code]) {
            seen_code[hdr->gu_code] = true;
            picked.push_back(e);
            std::printf("Picked expert=%d gu_code=%u dn_code=%u\n", e, hdr->gu_code, hdr->dn_code);
        }
    }
    bool ok0 = run_on_device(0, lay, src, picked);
    bool ok1 = run_on_device(1, lay, src, picked);
    return (ok0 && ok1) ? 0 : 2;
}
