# K2-HW-R5 Report — 1M Context (YaRN 4x) / Parallel = 3 / P5000 Helper AUTO / RAM <= 50–55 GiB

## Overall Status: **PARTIAL** (`Outcome A: PASS`, `Outcome B & C at 1M/P3: NOT_MET`)

## 1. Outcome Summary Matrix
| Outcome | Target | Result | Peak Global RAM (GiB) | Key Technical Evidence |
|---|---|---|---:|---|
| **A** | `1M / Parallel = 1` (`YaRN 4x + INT8 + Lazy/Shrink + P5000 AUTO`) | **PASS** | **33.77** (`<=50`) | `957709` actual prompt tokens, `{'trace_id': True, 'override_host': True, 'root_error': True}`, `99.98%` cache reuse (`23817`/`23821`), `9.35 GiB` Lazy Shrink back, Lab RCA `stop=True` (`7` tools) |
| **B** | `1M / Parallel = 3` (mixed loads, `P5000 AUTO`, `<=55 GiB`) | **NOT_MET** | N/A (VRAM wall) | `8 GiB` CUDA0 VRAM wall: INT8 (`kvres=20480/12288`) rejects `slot 2` (`--batch 3 -> 2`); K8V4 (`kvres=4096`) leaves `0.10 GiB` -> `0` CUDA0 expert slots -> `P5000 Helper` disabled |
| **C** | `1M / Parallel = 3` (3x near-full `1M`, `P5000 AUTO`, `<=55 GiB`) | **NOT_MET** | N/A (VRAM + RAM wall) | Blocked by `8 GiB` CUDA0 VRAM wall AND `layer.cpp:1033` global pinning (`4 x 10.31 GiB` INT8 KV + `11.34 GiB` experts + `4 GiB` conv + OS ≈ `62.6 GiB` > `55 GiB`) |
| **Envelope** | `256K / Parallel = 3` (`INT8 + Lazy/Shrink + Spill + P5000 AUTO`) | **PASS** | **36.025** (`<=50`) | `3/3` Lab (`114.93s`, `0` nested errors), cancel `[False, True, True]`, `3x159,517` concurrent (`http=[200, 200, 200]`, SSD Spill `6989.0 MiB`, `pswpout=0`) |

## 2. CP0 Source Audit Findings (`69332f62`)
- **`layer.cpp:1033-1047` (`qsa_kv_host_ensure`):** Loops over **all** `g_kv_lazy` states (`1 main + P batch slots`) and pins every state to the same `max_pos + 64`. Lazy KV does NOT pin slots independently.
- **`generate.cpp:25711-25730` (`qsa_kv_host_shrink`):** Only unpins back to `16,384` cells when all batch slots are idle (`bslot_ss.empty()`).

## 3. Exact 8 GiB CUDA0 VRAM Wall Proofs (Failed/Downgraded Runs Preserved)
- **`1M / P3 / INT8 / kvres=20480`:** `WARNING: --batch 3: slot 2's session does not fit on CUDA0 (1.78 GiB each, 0.15 GiB free); 2 slots`
- **`1M / P3 / INT8 / kvres=12288`:** `WARNING: --batch 3: slot 2's session does not fit on CUDA0 (1.70 GiB each, 0.39 GiB free); 2 slots`
- **`1M / P3 / K8V4 / kvres=4096`:** `expert cache auto: 0.10 GiB free -> 0 slots`; `remote experts need --expert-profile, a CUDA0 expert cache and the expert pool`
- **`1M / P3 / K8V4 / kvres=0`:** `strata generate: session state allocation failed`
- **`1M / P2 / K8V4 / kvres=4096`:** `expert cache auto: 0.10 GiB free -> 0 slots` (`P5000 Helper` disabled even at `P2`)
- **`512K / P3 / INT8 / kvres=8192`:** `token graph hit path: 270 resident experts` -> `prefill: device buffers for a chunk of 512 tokens do not fit (4 of 7786 MiB free)`

## 4. Hardware Upgrade / Architecture Recommendation for Owner
- On current hardware (`RTX 2070 SUPER 8 GiB + Quadro P5000 16 GiB + 62.8 GiB RAM`): use **`1M / Parallel = 1`** for deep single-session `1M` analysis (`33.77 GiB` peak RAM), and **`256K / Parallel = 3`** for concurrent multi-session AIOps (`36.025 GiB` peak RAM, `P5000 Helper AUTO` active, SSD spill `6,989 MiB`).
- To achieve **Outcome C (`3 × 1M` simultaneously + `P5000 Helper AUTO` + `<= 55 GiB` RAM)**: requires **`>= 16 GiB` VRAM on Primary GPU0** (to fit 4× `1M` sessions + `>= 1,285` CUDA0 expert slots + prefill buffers) AND **`>= 96–128 GiB` host RAM** (or per-slot independent Lazy KV pinning).

## 5. Production Baseline Restored
- **Restored:** `True` (`64K / Parallel=1 / P5000 OFF`, `:18000/health` OK, `:4096/global/health` OK, Strata SHA-256 `bf34f2fe...`).
