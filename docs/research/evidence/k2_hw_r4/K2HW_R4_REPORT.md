# K2-HW-R4 Final Execution Report (Q4S Parity, P5000 Helper, 256K/512K/1M Context, Parallel 2/3)

## 1. Thermal Limits & Lab Execution Governance
- **Owner-approved thermal thresholds (`#7918227411`):** GPU0 (`RTX 2070 SUPER`) `<= 90°C`, GPU1 (`Quadro P5000`) `<= 92°C`.
- **Owner-delegated Lab permissions:** `is_owner_delegated_lab_permission` auto-approved Lab read/SSH/SQL/Docker commands without touching `portal_live`.
- **Invariants preserved:** `Qwen4-35B-A3B-Compact` (`Q4S`), `effort: high`, `thinking: on`, `--spec 3 --spec-long-ctx 3072`, `39/39` `harness2/` upstream files unchanged, no Layer Split.

## 2. Gate A — Q4S Numerical Parity (Official `q4s_parity` + Fixed Real-Blob Oracle)
### 2.1. Official Strata Upstream `q4s_parity` (SHA-256 `d092fc53...`)
**GPU 0 (`NVIDIA GeForce RTX 2070 SUPER`, `UUID: GPU-7f2cdd9d-5fb7-22a8-ddb4-cb0366caf53c`, `sm_75`):**
```text
PASS [1/4] q4s_fwht128 (out-of-place & in-place): 0 ULP
PASS [2/4] q4s_expert_grouped direct (all 8 codes + MTP + strided grid): 38 entries across 8 S_K codes + MTP (sxd_off=-1) -> max_ulp=0
PASS [3/4] CUDA/HIP Graph replay #1: 38 entries across 8 S_K codes + MTP (sxd_off=-1) -> max_ulp=0
PASS [3/4] CUDA/HIP Graph replay #2 (new input): 38 entries across 8 S_K codes + MTP (sxd_off=-1) -> max_ulp=0
PASS [4a/4] q4s_prefill_grouped_host scalar exact (162 entries, all 8 codes + MTP): 0 ULP
PASS [4b/4] q4s_prefill_grouped_host Tensor-Core sm_70+ (162 entries): max_rel_l2=6.661e-07 max_abs=4.883e-04
EXIT_CODE=0
```
**GPU 1 (`Quadro P5000`, `UUID: GPU-4837ff47-29c0-9d1b-ecb1-3b9b816a5504`, `sm_61`):**
```text
PASS [1/4] q4s_fwht128 (out-of-place & in-place): 0 ULP
PASS [2/4] q4s_expert_grouped direct (all 8 codes + MTP + strided grid): 38 entries across 8 S_K codes + MTP (sxd_off=-1) -> max_ulp=0
PASS [3/4] CUDA/HIP Graph replay #1: 38 entries across 8 S_K codes + MTP (sxd_off=-1) -> max_ulp=0
PASS [3/4] CUDA/HIP Graph replay #2 (new input): 38 entries across 8 S_K codes + MTP (sxd_off=-1) -> max_ulp=0
PASS [4a/4] q4s_prefill_grouped_host scalar exact (162 entries, all 8 codes + MTP): 0 ULP
PASS [4b/4] q4s_prefill_grouped_host scalar fallback (HIP/sm_60) (162 entries): max_rel_l2=0.000e+00 max_abs=0.000e+00
EXIT_CODE=0
```
### 2.2. Fixed Real-Blob + `RemoteExperts` Parity (`gate_a_q4s_parity_v2.cu`, SHA-256 `3d7c55d6...`)
```text
Picked expert=0 gu_code=7 dn_code=3 sxd_off=0
Picked expert=2 gu_code=3 dn_code=4 sxd_off=0
Picked expert=8 gu_code=4 dn_code=5 sxd_off=0
STAGE_SAMPLE g=0 e=0 h[0..2]=(7.441618e-05,4.573934e-05,-1.660801e-05) h_rot[0..2]=(-7.068444e-06,-2.010028e-05,-1.102010e-06) cpu_out[0..2]=(1.464760e-05,-4.083512e-05,1.627440e-06)
GPU0_SAMPLE[0..2]=(1.464760e-05,-4.083512e-05,1.627440e-06) GPU1_SAMPLE[0..2]=(1.464760e-05,-4.083512e-05,1.627440e-06)
GPU0_VS_CPU dev=0 name=NVIDIA GeForce RTX 2070 SUPER sm=75 max_abs=0.000000e+00 max_rel=0.000000e+00 max_ulp=0 nan_inf=0
GPU1_VS_CPU dev=1 name=Quadro P5000 sm=61 max_abs=0.000000e+00 max_rel=0.000000e+00 max_ulp=0 nan_inf=0
GPU1_VS_GPU0 max_abs=0.000000e+00 max_rel=0.000000e+00 max_ulp=0 nan_inf=0
REMOTE_EXPERTS_INIT k=8 n_tok=3
REMOTE_EXPERTS_CUDA1 resident=3 owned=24/24 computed=24 max_abs_vs_cpu=0.000000e+00 max_ulp_vs_cpu=0 max_abs_vs_gpu1=0.000000e+00 max_ulp_vs_gpu1=0
EXIT_CODE=0
```
- Removing the double `q4_silu` / `S_xd` bug from the CPU oracle and matching `q4_lite` geometry yields **bit-exact `0.000000e+00` (`max_ulp = 0`, `nan_inf = 0`, `EXIT_CODE = 0`)** across CPU vs `GPU0 (sm_75)`, CPU vs `GPU1 (sm_61)`, `GPU1 vs GPU0`, and `RemoteExperts::begin()/finish()` (`24/24` owned, `0 ULP`).

### 2.3. Historical Defective Oracle Log (Preserved for Audit)
```text
Picked expert=0 gu_code=7 dn_code=3
Picked expert=2 gu_code=3 dn_code=4
Picked expert=8 gu_code=4 dn_code=5
GATE_A_PARITY dev=0 name=NVIDIA GeForce RTX 2070 SUPER sm=75 groups=3 entries=6 max_abs_diff=1.253549e-04 max_ulp=1314586624 nan_inf=0
GATE_A_PARITY dev=1 name=Quadro P5000 sm=61 groups=3 entries=6 max_abs_diff=1.253549e-04 max_ulp=1314586624 nan_inf=0
```
- `gate_a_q4s_parity.cu` (historical) had a defective double-activation CPU oracle and asserted `< 1e-6` (`exit code 2`, masked as `0` by `| tee`).

## 3. P5000 Native Q4S Helper Optimization (`helper_off` vs `helper_auto`, `64K / P1`)
| Config | Workload | Wall (s) | Stop | Nested `ok=false` Errors | Decode (tok/s) | Expert Hit (%) | Max T0 / T1 (°C) | Max VRAM1 (MiB) |
|---|---|---:|:---:|---:|---:|---:|:---:|---:|
| `helper_off` | `run_1` | 273.28 | `True` | 0 | 47.01 | 80.14 | 83 / 42 | 7 |
| `helper_off` | `run_2` | 459.71 | `True` | 4 | 44.0 | 79.05 | 84 / 47 | 7 |
| `helper_auto` | `run_1` | 253.12 | `True` | 3 | 56.23 | 90.0 | 84 / 69 | 8951 |
| `helper_auto` | `run_2` | 455.58 | `True` | 13 | 55.53 | 89.28 | 84 / 72 | 8951 |

- `helper_auto` (`--expert-cache-device1 auto`) allocated **`2,414` slots (`2.87 GiB`) on GPU0 + `7,826` additional experts (`8.47 GiB`) on CUDA1 = `10,240` total expert slots**, raising decode speed from `44.00–47.01 tok/s` to **`55.53–56.23 tok/s`** (+19–26%) and Expert Hit from `79.05–80.14%` to **`89.28–90.00%`**.

## 4. Context Ramp (`256K -> 512K -> 1M` with `Helper AUTO + --kv-resident 20480`, `P1`)
| Context | HTTP | Actual Prompt Tokens | Accuracy (Start/Mid/End) | TTFT (s) | Decode (tok/s) | Expert Hit (%) | Max T0 / T1 (°C) | Min RAM Avail (MiB) | Major Faults |
|---:|---:|---:|:---:|---:|---:|---:|:---:|---:|---:|
| `262144` | 200 | 257195 | `3/3` | 276.33 | 49.3 | 94.5 | 83 / 49 | 38069 | 31 |
| `524288` | 200 | 379115 | `3/3` | 445.51 | 46.9 | 94.8 | 84 / 57 | 34257 | 128 |
| `1048576` | 200 | 748283 | `3/3` | 1622.35 | 47.2 | 95.1 | 84 / 61 | 30476 | 13175 |

## 5. Parallel = 2 & Parallel = 3 (`64K`, `Helper AUTO + --kv-resident 20480`)
| Parallel | Direct Wall (s) | Simultaneous Overlaps | Markers Clean | Aggregate Completion (tok/s) | OpenCode Slots Stop | OC Wall (s) | OC Nested `ok=false` | Cancel Isolation | OC GPU TimeSeries |
|---:|---:|---:|:---:|---:|:---:|---:|---:|:---:|:---:|
| `P2` | 6.684 | 3 | `True` | **51.77** | `3/3` | 533.7 | 11 | `[False, True, True]` | `MISSING/NOT_INSTRUMENTED` |
| `P3` | 6.197 | 3 | `True` | **56.16** | `3/3` | 374.25 | 3 | `[False, True, True]` | `MISSING/NOT_INSTRUMENTED` |

## 6. Recommended Optimal Configurations
1. **Single Deep Session (`Parallel=1`):** `--expert-cache-device1 auto --kv-resident 20480 --max-context 65536` (or `262144` / `524288` for deep long-context analysis: `49.3 / 46.9 tok/s` decode, `94.5–94.8%` expert hit, `pgmajfault = 31 / 128`).
2. **Parallel = 2 (`64K`):** `--parallel 2 --expert-cache-device1 auto --kv-resident 20480` (`51.77 tok/s` aggregate completion rate, `3/3` unblocked Lab tasks, clean `[False, True, True]` cancel isolation).
3. **Parallel = 3 (`64K`):** `--parallel 3 --expert-cache-device1 auto --kv-resident 20480` (`56.16 tok/s` aggregate completion rate, `3/3` unblocked Lab tasks, clean `[False, True, True]` cancel isolation).
4. **Maximum Practical Context Window:** **`524,288` tokens (`512K`)** (`379,115` actual prompt tokens tested, `445.5s` TTFT, `46.9 tok/s` decode, `3/3` accuracy, `pgmajfault = 128`); **`1,048,576` tokens (`1M`)** is partially verified at **`748,283` actual prompt tokens** (`3/3` accuracy, `47.2 tok/s` decode, `1,622.4s` prefill, `pgmajfault = 13,175`).
5. **Hardware Utilization:** `RTX 2070 SUPER` (`GPU0`) as main compute + `Quadro P5000` (`GPU1`) as Native Q4S Expert Helper (`7,826` cached experts) + `64 GiB RAM` (`--kv-resident 20480` + conversation cache `24,576 MiB`).

## 7. Production Baseline Restored
- **Restored:** `True` (`expected_ctx=65536`, `parallel=1`, `P5000 OFF`).
