# K2-HW-R5 FINAL TARGET — `512K / Parallel = 3 / P5000 Helper AUTO` Report

- **Directive:** `#7935524456` (Owner-selected single target profile: `512K`, `Parallel=3`, `INT8`, `YaRN 2x`, `RTX 2070 SUPER` Main, `Quadro P5000` Helper AUTO)
- **Candidate Binary:** `/data/aiops-qwen4/k2hw_r3_build/Strata/engine/build_k2hw_r3/strata` — SHA-256 `487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3`
- **Pre-Test Host Baseline:** `GlobalUsed = 21.135 GiB`, `MemAvailable = 41.643 GiB`
- **Outcome:** **`FAILED_STARTUP`** (after 2 bounded candidate attempts; `512K / Parallel = 3` cannot allocate `prefill 512` device buffers on `8 GiB` `RTX 2070 SUPER` while keeping nonzero `CUDA0` expert cache + `P5000 Helper AUTO`).

## 1. Two Bounded Candidate Results
| Candidate | Flags | CUDA0 Slots | CUDA1 (P5000) Slots | Prefill 512 Buffer Result | Status |
|---|---|---:|---:|---|---|
| `final_512k_r640` | `--max-context 524288 --rope-scaling yarn --rope-scale 2 --yarn-orig-ctx 262144 --kv int8 --kv-resident 8192 --vram-reserve-mib 640 --prefill 512 --batch 3` | `145` (`0.18 GiB`) | `10,095` (`11.15 GiB`) | `154 of 7786 MiB free at the failure; 423 MiB taken, the failing buffer wanted 256 MiB` (short `102 MiB`) | `STARTUP_FAILED` |
| `final_512k_r704` | Same, with `--vram-reserve-mib 704` | `95` (`0.12 GiB`) | `10,145` (`11.22 GiB`) | `218 of 7786 MiB free at the failure; 423 MiB taken, the failing buffer wanted 256 MiB` (short `38 MiB`) | `STARTUP_FAILED` |

## 2. Fallback Recommendation (Measured & Verified in R5)
Per `#7935524456` Section 3.4 (*"if two starts fail, retain measured 256K/P3/AUTO as fallback recommendation, no more R&D"*):
- **Concurrent Multi-Session Profile (`Parallel = 3`):** **`256K / Parallel = 3 / INT8 / kv-resident 12288 / Lazy+Shrink / SSD Spill / P5000 Helper AUTO`** (verified in `docs/research/evidence/k2_hw_r5/cp2/cp2_p3_envelope_results.json`: `3/3` OpenCode Lab `0` nested errors, cancel `[False, True, True]`, `3 × 159,517` concurrent tokens `36.025 GiB` peak Global RAM `<= 50 GiB`, SSD Spill `6,989 MiB`, `pswpout=0`).
- **Deep Single-Session Profile (`1M`):** **`1M / Parallel = 1 / YaRN 4x / INT8 / Lazy+Shrink / P5000 Helper AUTO`** (verified in `cp1_results.json`: `957,709` actual prompt tokens, `33.77 GiB` peak Global RAM).

## 3. Production Baseline Restored
- Restored `64K / Parallel=1 / P5000 OFF` (`compact-64k.json`), `:18000/health` OK, `:4096/global/health` OK, `:8080/v1/models` `loaded` (`65536`), Strata SHA-256 `bf34f2fe08ff8815be98c69c01be60c322025db29329b885844292d053420915`.
