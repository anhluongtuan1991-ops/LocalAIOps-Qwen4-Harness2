# K2-HW-R7 Report — `512K / Parallel = 3 / P5000 AUTO` with `--no-prefill-borrow` + `STRATA_OWNED_PRICE=exact`

- **Verdict:** **`NOT_FEASIBLE_BY_BUDGET`** on `8 GiB RTX 2070 SUPER` (`CUDA0`).
- **Candidate Binary:** `/data/aiops-qwen4/k2hw_r3_build/Strata/engine/build_k2hw_r3/strata` — SHA-256 `487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3`
- **Pre-Test Baseline:** `GlobalUsed = 22.666 GiB`, `MemAvailable = 40.112 GiB`

## 1. Measured Exact Allocation Budget (`k2hw-r7-512k-exact.engine.log`)
- **Child Engine Argv:** `--max-context 524288 --rope-scaling yarn --rope-scale 2 --yarn-orig-ctx 262144 --kv int8 --kv-resident 4096 --expert-cache auto --expert-cache-device1 auto --prefill 256 --no-prefill-borrow --vram-reserve-mib 192 --batch 3 --mtp ... --spec 3` (wrapper `serve.server` handles `--spec-long-ctx 3072` internally without passing it as a child flag).
- **Exact Measured Lines:**
  - `strata generate: --batch: 3 slot sessions on CUDA0 (0.87 GiB each); 2.04 GiB free` (`2.60 GiB` total for 3 batch slots)
  - `strata mtp: draft layer loaded (Q4S .strata), 418 MiB of VRAM (experts 308, dense 65)`
  - `strata generate: STRATA_OWNED_PRICE=exact: the prompt path's own buffers for a 256-token chunk: 948 MiB (the 0.1.39 rule: 330 MiB)`
  - `strata generate: expert cache auto: 0.98 GiB free, 192 MiB reserved (+4 MiB for the draft head) -> 0 slots`
  - `strata generate: remote experts need --expert-profile, a CUDA0 expert cache and the expert pool`
- **Root Cause:** Free VRAM on `CUDA0` before expert cache & owned prefill is **`0.98 GiB` (`~1,004 MiB`)**, whereas `STRATA_OWNED_PRICE=exact` prices owned `prefill 256` (2 MiB page-rounded + contiguous ring in `prefill.cpp:4175-4196`) at **`948 MiB` + `64 MiB` margin = `1,012 MiB`** (`+192 MiB` extra reserve + `4 MiB` draft head = `1,208 MiB`). Even with zero extra reserve, owned `prefill 256` exceeds `0.98 GiB`, leaving **`0` primary expert slots** and disabling `P5000 Helper AUTO`.

## 2. Source-Native Alternatives & Hardware Sizing
- **Untested Source-Native Options (require separate Owner approval):**
  - `--kv-resident` below `4096` (`STRATA_KV_RESIDENT_MIN=2048` in `layer.cpp:1010`) saves only `~85 MiB` across 4 states, still leaving insufficient headroom for `1,012 MiB` owned prefill + nonzero CUDA0 expert cache + `mtp_bind`.
  - Disabling `--mtp` saves `418 MiB` VRAM, which violates R7's invariant (`keep MTP`).
- **Hardware Sizing:** Upgrading Primary `GPU0` from `8 GiB` → **`>= 12–16 GiB` VRAM** resolves the `0.98 GiB` bottleneck cleanly while preserving `INT8`, `MTP`, `Parallel = 3`, and `Quadro P5000` as `Helper AUTO`.

## 3. Production Baseline Verified Restored (`256K / Parallel = 3 / P5000 Helper AUTO`)
- Verified in `restore_256k_verify.log`: `:18000/health` OK, `:4096/global/health` OK, `:8080/v1/models` `loaded` (`262144`), `--batch 3`, `GPU0 = 7,133 MiB`, `GPU1 = 10,417 MiB` (`P5000 Helper AUTO` active).
- Unit tests: `18/18` PASS (`EXIT_CODE=0`), `39/39` `harness2/` unchanged.
