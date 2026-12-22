# K2-HW-R6 Priority 2 — `512K / Parallel = 3 / P5000 AUTO` Source Audit, VRAM Budget & Hardware Proposal

- **Status:** **`512K / Parallel = 3` NOT_MET on 8 GiB GPU0** (bounded test `r6_512k_kv4096_r704` failed prefill 512 buffer allocation by `38 MiB`; Production restored and verified at **`256K / Parallel = 3 / P5000 Helper AUTO`**).

## 1. B1 — Exact Source Audit & CUDA0 VRAM Budget (`7,786 MiB` Usable on `RTX 2070 SUPER 8 GiB`)
From `layer.cpp:977-1019`, `BATCHING.md`, and `k2hw-r5-r6_512k_kv4096_r704.engine.log`:
| Allocation Component (`512K / P3 / INT8 / kvres=4096 / r704`) | Measured CUDA0 VRAM | Notes |
|---|---:|---|
| Dense Arena (`492` native matrices) | `1,772 MiB` | Fixed (`1.73 GiB`) |
| HC Q8 Projections (`0.34 GiB`) | `348 MiB` | Fixed |
| `1` Main + `3` Batch Slot Sessions (`--max-context 524288`, `kvres=4096`) | `~4,195 MiB` | Scales with `max_context` (indexer/RoPE + `4096`-cell KV ring) |
| MTP Draft Head + KV | `~418 MiB` | Speculative `--spec 3` |
| Native Expert Cache (`225` slots, `auto` above `704 MiB` reserve) | `297 MiB` (`0.29 GiB`) | Too few slots (`< ~511`) to borrow for prefill |
| Remaining Free Before Prefill Buffers | `~704 MiB` (reserve) | `prefill 512` took `423 MiB`, left `218 MiB`, next buffer wanted `256 MiB` (**short `38 MiB`**) |

- **Key Finding:** Dropping `--kv-resident` from `8192` → `4096` freed `~170 MiB` VRAM, but `--expert-cache auto` absorbed all `~170 MiB` into primary expert slots (`95 → 225` slots), still leaving `218 MiB` vs `256 MiB` needed for `prefill 512` (`--vram-reserve-mib 704`).

## 2. B2 — Bounded Validation Outcome
- **`r6_512k_kv4096_r704` (`--max-context 524288 --rope-scaling yarn --rope-scale 2 --yarn-orig-ctx 262144 --kv int8 --kv-resident 4096 --vram-reserve-mib 704 --prefill 512 --batch 3`):** `STARTUP_FAILED` (`218 of 7786 MiB free; failing buffer wanted 256 MiB`).
- Per `#7936478995` B2, stopped without further guessing; restored **`256K / Parallel = 3 / P5000 AUTO`** (`restore_256k_verify.log`: `:18000/health` OK, `:4096/global/health` OK, `:8080/v1/models` `loaded` `262144`).

## 3. B3 — Server Hardware Inventory & Upgrade Options (For Owner Decision)
- **Measured Server Inventory (`10.176.69.41`):**
  - **Motherboard:** `HUANANZHI X99-F8D PLUS` (Dual LGA 2011-3, 8× DDR4 DIMM slots, 4 channels/socket).
  - **CPUs:** Dual `Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz` (`56` logical CPUs, 2 NUMA nodes).
  - **GPUs:** `RTX 2070 SUPER 8 GiB` (`82:00.0`, `sm_75`, NUMA 1) + `Quadro P5000 16 GiB` (`84:00.0`, `sm_61`, NUMA 1, PCIe Gen3 x16).
  - **NVMe:** `MAXIO MAP1202` (`/data`, `390 GiB` free, `1.3 GB/s` write, `1.6 GB/s` read).
- **Component-by-Component Assessment:**
  1. **Primary GPU VRAM (Mandatory for `512K/1M + P3`):** Adding RAM/CPU/SSD does **not** fix the `CUDA0` `8 GiB` VRAM wall. Upgrading Primary `GPU0` from `8 GiB` → **`>= 16 GiB VRAM`** (e.g., `RTX 4060 Ti 16GB` / `RTX 4070 Ti SUPER 16GB` / `RTX 4080 16GB` / `RTX 3090 24GB`, verifying PSU & dual-slot clearance) immediately gives `+8–16 GiB` `CUDA0` headroom: `512K / P3` and `1M / P3` fit all 4 sessions + `> 1,500` CUDA0 expert slots + `prefill 4096` buffers, while keeping `Quadro P5000 16 GiB` as `Helper AUTO`.
  2. **Host RAM (Mandatory for `3×512K` or `3×1M` concurrent pinned KV):** Current `62.8 GiB` (`64 GiB` installed) handles `256K / P3` (`~36 GiB` peak) and `512K / P3` (`~20.6 GiB` KV for 4 states + `11.3 GiB` experts + `4 GiB` conv + `~6 GiB` OS ≈ `42 GiB`, fits under `50 GiB`!). For **`3 × 1M` (`1M / P3`)**, `layer.cpp:1033` global pinning reserves `4 × 10.31 = 41.25 GiB` (`~62.6 GiB` total) → upgrading to **`128 GiB` DDR4 ECC RDIMM** (balanced across 8 DIMM slots / 4 channels per socket on `X99-F8D PLUS`) is required for `1M / P3`.
  3. **NVMe SSD & CPU:** `MAXIO MAP1202` (`1.3–1.6 GB/s`, `390 GiB` free) and dual `Xeon E5-2680 v4` (`56` threads) are sufficient for `256K / P3` and `512K / P3`; no immediate SSD/CPU upgrade needed.
