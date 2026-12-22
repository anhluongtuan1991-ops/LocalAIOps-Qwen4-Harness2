# K2-HW-R6 Checkpoint A — GO-LIVE `256K / Parallel = 3 / P5000 Helper AUTO`

- **Status:** **`GO_LIVE_256K / QA_REVIEW`** (Permanent Production Baseline active on `10.176.69.41`; no rollback to `64K / P1 / P5000 OFF`)
- **Candidate Binary:** `/data/aiops-qwen4/k2hw_r3_build/Strata/engine/build_k2hw_r3/strata` — SHA-256 `487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3`
- **Persistent Launch Configs:** `/home/anhlt/.local/state/strata/launch/compact-256k-p3.json` & `/home/anhlt/.local/state/strata/launch/compact-64k.json` (backup saved at `/data/aiops-qwen4/backups/pre_r6_golive_20261222/`)
- **OpenCode Provider Limit:** `/home/anhlt/.config/opencode/opencode.json` updated to `"context": 262144`
- **Production NVMe Spill Dir:** `/data/aiops-qwen4/data/strata_spill_prod` (isolated from Lab spill dir)
- **Restore Guard:** `knowledge/k2hw_followup/safe_switcher.py` updated so `restore_production_256k_p3` / `restore_production_64k_p1` always restore `256K / Parallel = 3 / P5000 Helper AUTO`.

## Verification Summary
- **Health & Models:** `:18000/health` `{"status": "ok"}`, `:4096/global/health` `{"healthy": true, "version": "local"}`, `:8080/v1/models` `loaded` with `max_model_len: 262144`, `context_length: 262144`.
- **Actual Engine Process (`PID 762833`):** `--max-context 262144 --kv int8 --kv-resident 12288 --prefill 4096 --expert-cache auto --expert-cache-device1 auto --conversation-cache-mib 4096 --conversation-cache-slots 12 --conversation-cache-min-tokens 2000 --conversation-spill-dir /data/aiops-qwen4/data/strata_spill_prod --conversation-spill-mib 16384 --ple-io direct --batch 3 --spec 3` (`STRATA_KV_HOST_LAZY=1`, `STRATA_KV_HOST_SHRINK=1`).
- **3-Session Concurrent Smoke (`golive_256k.py --smoke-only`):**
  - `oc_stops = [True, True, True]`, `wall = 77.2s`, `cancel = [False, True, True]`.
  - Global Host RAM: `25.201 GiB` ready -> `26.844 GiB` post-smoke (`<= 50 GiB`).
  - Engine log (`compact-256k-p3.engine.log`) confirms 3 active slots + `CUDA1` active compute.
