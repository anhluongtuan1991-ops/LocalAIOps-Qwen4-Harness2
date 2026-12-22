# K2-HW-R5 CP0 — Source Audit & Hardware Preflight

- **Baseline Commit:** `939d711b9036cdb599de49116df180f07f9f2f8e` (`knowledge/k1-native-admission`)
- **Candidate Strata Binary:** `/data/aiops-qwen4/k2hw_r3_build/Strata/engine/build_k2hw_r3/strata` — SHA-256 `487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3`
- **Upstream Base SHA:** `69332f62ec804194c8c32070e49c8bf4610a96a8` (modified `engine/src/core/remote_experts.cpp` only)
- **Model / Quant:** `Qwen4-35B-A3B-Compact` (`Q4S`, `Compact.gguf` `3.4G`, `dense.bin` `1.8G`, `q4_lite` geometry, `n_expert_used=8`, trained context `262144`)

## 1. Hardware & Baseline Telemetry (`10.176.69.41`)
- **RAM:** `MemTotal = 64,284 MiB (~62.78 GiB)`, baseline `MemAvailable = 42,897 MiB (~41.89 GiB)`, `Swap = 8,191 MiB` (`1,593 MiB` used pre-test).
  - **R5 Target (`#7932516769`):** Global host `MemTotal - MemAvailable <= 50 GiB` normal operation, **`<= 55 GiB` peak acceptance** (`MemAvailable >= 7.8 GiB` safety floor).
- **CPU / NUMA:** Dual `Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz`, `56` threads (`2` sockets × `14` cores × `2` threads), `2` NUMA nodes (`0-13,28-41` and `14-27,42-55`).
- **GPUs & PCIe:**
  - `GPU 0`: `NVIDIA GeForce RTX 2070 SUPER` (`8192 MiB`, `sm_75`, `0000:82:00.0`, PCIe Gen1 idle x8) — Primary GPU.
  - `GPU 1`: `Quadro P5000` (`16384 MiB`, `sm_61`, `0000:84:00.0`, PCIe Gen1 idle x16) — Native Q4S Expert Helper (`--expert-cache-device1 auto`).
- **NVMe / Spill Tier:** `/data` (`/dev/mapper/ubuntu--vg-data` on NVMe, `390 GiB` free), non-destructive direct I/O probe (`64 MiB`): **`1.3 GB/s` write**, **`1.6 GB/s` read**. Isolated spill directory: `/data/aiops-qwen4/k1_eval/r5_spill_test`.

## 2. Source Audit of Native Flags & Lazy KV (`69332f62`)
1. **YaRN (`engine/src/program/generate.cpp:1024-1035`):**
   - `--rope-scaling yarn --rope-scale 4 --yarn-orig-ctx 262144` sets `K::rope_scaling()` globally for one process config (`max_context = 1048576`).
2. **Lazy KV & Shrink (`engine/include/strata/core/kv_lazy.hpp`, `engine/src/core/layer.cpp:641-701, 1026-1132`):**
   - `STRATA_KV_HOST_LAZY=1`: reserves whole `QsaState` host copy via anonymous `mmap`, pins in page-aligned steps (`>= 8,192` cells; initial floor `kKvLazyFirstCells = 16,384` cells).
   - **CRITICAL FINDING (`layer.cpp:1033-1047`):** `qsa_kv_host_ensure(int64_t cells)` iterates over **ALL** `g_kv_lazy` states (`for (auto& l : g_kv_lazy)`) and pins **every** state (`main + all batch slots`) to the **same** `cells` (`max_pos + 64`). It does **NOT** pin each slot independently!
   - `STRATA_KV_HOST_SHRINK=1` (`generate.cpp:25711-25730`): `qsa_kv_host_shrink(keep)` only triggers when `bslot_ss.empty()` (all batch slots idle/parked), unpinning back down to `kKvLazyFirstCells = 16,384` via `MAP_FIXED` anonymous remap.
3. **SSD Conversation Spill (`engine/src/program/generate.cpp:1358-1365`):**
   - `--conversation-spill-dir /data/aiops-qwen4/k1_eval/r5_spill_test` + `--conversation-spill-mib <N>` (non-persistent by default; evicted RAM checkpoints spill to NVMe).

## 3. Analytical RAM Budget (`--kv int8` vs `--kv k8v4`)
- **INT8 (`10,560 B/tok`):** `1M` state = `10.31 GiB`. With `--batch 3` (`4` states: `1 main + 3 slots`), full `1M` pins **`41.25 GiB`** KV + `~11.34 GiB` expert arena + `~4 GiB` conv cache + `~6 GiB` OS = **`~62.6 GiB`** (> `55 GiB` limit).
- **K8V4 (`8,160 B/tok`):** `1M` state = `7.97 GiB`. `4` states = **`31.88 GiB`** KV + `~11.34 GiB` expert arena + `~4 GiB` conv cache + `~6 GiB` OS = **`~53.2 GiB`** (must be empirically measured under `MemTotal - MemAvailable <= 55 GiB`).
