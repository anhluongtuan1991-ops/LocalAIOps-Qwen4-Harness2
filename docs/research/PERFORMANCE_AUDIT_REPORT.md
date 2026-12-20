# Task A — Performance Root-Cause Audit (`0af733e19f5b92429e7295a8260a9c831773f47c`)

**Status**: `RESEARCH_REPORT / QA_REVIEW` (Read-only audit on unchanged baseline; **0 source/config/model edits**).

---

## 1. Verified Baseline Environment & Configuration

| Thành phần | Giá trị thực tế xác minh |
|---|---|
| **Git HEAD & Deployed SHA** | `0af733e19f5b92429e7295a8260a9c831773f47c` (khớp `GET http://10.176.69.41:18000/api/version`) |
| **Harness² Upstream** | `google-research/harness2@6868817518876de8fd170c6a8354daca273b6191` (**39/39** Git blob SHA khớp, 0 mismatch) |
| **OpenCode Executor** | `anomalyco/opencode@23fb5e0516c99ac04a1aa46c193efda2e1b9bb24` (v1.14.18) + **Bun `1.3.11`** |
| **Inference Engine** | `strata 0.1.84` (`component:strata-q4-lite`, `arch: qwen4exp_q4_lite`), endpoint `http://127.0.0.1:8080/v1`, `--parallel 1` |
| **Model Artifact** | `qwen4-35b-a3b-compact` (`Compact.gguf` + `Qwen4-35B-A3B-PLE-Q8_0.gguf` + `mtp/rt`), `max_context: 65536` (`n_ctx: 65536`, `max_output_tokens: 65528`) |
| **Strata Launch Flags** | `--ple-io direct --expert-cache auto --kv-grow --prefill 4096 --kv int8 --spec 2 --max-context 65536 --conversation-cache-mib 15872 --spec 3 --spec-long-ctx 3072`, `STRATA_PREFILL_CPU_SHARE=auto` |
| **Hardware & Offload** | **RTX 2070 SUPER** (`0=main`, `7213/8192 MiB` VRAM, `32–83°C`), **Quadro P5000** (`1=off`, `7/16384 MiB`, `0%`), RAM `22.96–23.08 / 62.78 GiB` |
| **OpenCode Provider Config** | `~/.config/opencode/opencode.json`: `provider.strata` (`@ai-sdk/openai-compatible`, `baseURL: http://127.0.0.1:8080/v1`, `limit: {context: 65536, output: 16384}`) |

---

## 2. Effective Reasoning Parameter Finding (`--variant high` vs Strata)

Kiểm tra trực tiếp source OpenCode v1.14.18 (`23fb5e0516c9`):
- `packages/opencode/src/provider/transform.ts:403-417`:
  ```ts
  if (
    id.includes("deepseek") || ... || id.includes("qwen") || ...
  )
    return {}
  ```
  Vì `"qwen4-35b-a3b-compact".includes("qwen")` là `true`, hàm `ProviderTransform.variants(model)` trả về **`{}`**.
- `packages/opencode/src/session/llm.ts:126-142`:
  `input.model.variants[input.user.model.variant]` bị `undefined` → `variant = {}`.
- **Kết luận**: Cờ CLI `--variant high` của OpenCode **không gửi bất kỳ tham số `reasoning_effort` hay `enable_thinking` nào** tới Strata. Việc model vẫn sinh reasoning tokens (`1–585` tokens/bước) là do **cấu hình phía Strata** (`compact-64k.json`: `"effort": "high", "thinking": "on"`).

---

## 3. Controlled Measurements (Unchanged Baseline)

### 3.1. Direct Strata vs OpenCode Native vs Harness² + OpenCode

| Thử nghiệm | Prompt / Context | Steps / LLM Calls | TTFT (s) | Total (s) | Prompt / Cached Read | Decode (tok/s) | Kết quả |
|---|---|---:|---:|---:|---:|---:|---|
| **A (`A_short`)** | Direct Strata short (`27` tok) | 1 / 1 | `1.837` | `2.190` | `27` / `0` | `39.66` | `OK` (`14` comp, `12` reason) |
| **B (`B_10k_cold`)** | Direct Strata cold `~12.6k` tok | 1 / 1 | `12.609` | `13.454` | `12,637` / `0` (`1,006.5 tok/s` prefill) | `39.05` | `READY_10K` (`33` comp, `27` reason) |
| **C1 (`C1_10k_replay`)** | Replay identical `12,637` tok | 1 / 1 | `0.111` | `0.841` | `12,637` / **`12,633`** (`99.97%` hit, `71 ms`) | `45.21` | `READY_10K` |
| **C2 (`C2_10k_extend`)** | Strict continuation (`12,662` tok) | 1 / 1 | `0.470` | `0.848` | `12,662` / **`12,633`** (`99.77%` hit, `429 ms`) | `50.26` | `EXTENDED_OK` |
| **D1 (`CHAT_INFRA` — `ses_183553fa5b08`)** | OpenCode native on `lab-infra` | 3 / 3 | `NOT_MEASURED` (CLI) | `24.985` | Step 1: `12,091` (`8,186` hit + `3,789` read)<br>Step 2: `13,407` (`12,090` hit)<br>Step 3: `13,866` (`13,406` hit) | ~`39–46` | `DONE` (`5.15.0-181-generic`, Nginx/HAProxy `200`) |
| **D2 (`CHAT_DB` — `ses_9f2143193108`)** | OpenCode native on `lab-pg` + `lab-mssql` | 2 / 2 | `NOT_MEASURED` (CLI) | `23.470` | Step 1: `12,320` (`8,186` hit + `3,774` read)<br>Step 2: `12,939` (`12,319` hit) | ~`39–46` | `DONE` (`PostgreSQL 14.25`, `SQL Server 2022`) |
| **E (`NATIVE_PPC` — `native_oc_ppc_v1`)** | `harness2.core.schedule.run_task` (`k=1, seq`) | `base1` (3 steps) + `inv1` (`480.4s`, 2 att) + `dom1` (`567.7s`, 2 att) + `c1` (`176.3s`) + `c1_rollout` + `exp` (`156.7s`) | `NOT_MEASURED` | **`985.73`** | 6 phiên OpenCode độc lập (`base1`, `inv1`, `dom1`, `c1`, `c1_rollout`, `experience.seq1`), mỗi phiên `~12K–28K` tokens | `40.8–43.7` (từ `engine.log`) | `status: ok`, `KEEP_BASE`, `experience: NO_ENTRY` |

### 3.2. Phân tách nguyên nhân gốc (Root-Cause Attribution)

1. **Nguyên nhân 1 — Concurrency Mismatch (`propose_workers=2` vs Strata `--parallel 1`)**:
   - Upstream `Proposer` / `recursion.py` chạy `inv1` và `dom1` đồng thời (`PHASE_WIDTH = 2`, `PROPOSER_CONCURRENCY = 2` tại `harness2/config.py:177-179`), nhưng `serve.server` chạy **`--parallel 1`**. Hai phiên OpenCode xếp hàng trên cùng 1 slot inference, đẩy thời gian `inv1` lên `480.4s` (2 attempts) và `dom1` lên `567.7s` (2 attempts).
2. **Nguyên nhân 2 — Strata Conversation Cache Eviction (`--conversation-cache-mib 15872`, `parked=4`)**:
   - Log engine (`compact-64k.engine.log`) ghi nhận: `conversation cache: parked 28761 tokens in 1064.9 ms; parked=4 bytes=2342223456 evictions=109/110`.
   - Bộ nhớ conversation cache `15.5 GiB` chỉ giữ được ~4 phiên `~12K–28K` token đồng thời. Trong `schedule.run_task` (6 phiên nối tiếp/song song), các phiên đẩy KV cache của nhau ra khỏi bộ nhớ, làm mất cache giữa các stage và tốn thêm ~`1.06s`/lần park + `12.6s` cold prefill khi miss.
   - Ngược lại, **trong cùng 1 phiên OpenCode đơn lẻ** (`D1`, `D2`), prefix cache đạt **`8,186` hit ở bước 1** và **`99.9%+` hit ở các bước 2–3**, nên tổng thời gian cả nhiệm vụ chỉ còn **`23.47s–24.99s`**!
3. **Nguyên nhân 3 — Overhead Prompt + Tool Schema của OpenCode (`~12K` tokens/step)**:
   - OpenCode v1.14.18 gửi ~`8,186` tokens system/tool schema mặc định + ~`3,780` tokens `AGENTS.md` (Harness² + Inventory metadata) = ~`12,000` tokens ngay bước 1. Khi cache lạnh, prefill `~1,006 tok/s` mất ~`12s`; khi cache nóng, chỉ mất `0.11s–0.47s`.
   - Ngoài ra, OpenCode CLI không tạo request title phụ khi truyền `--title <sid>` (xác minh trong `opencode-local.db`: chỉ có đúng `1` session, `0` request title phụ).
4. **Nguyên nhân 4 — Sự cố môi trường đã ghi nhận (đã sửa ở `0af733e`, từng gây chậm 6–14 phút trước đó)**:
   - Trước `0af733e`, `python3` trong OpenCode `bash` trỏ vào Python 3.10 hệ thống trong khi `pylibs` build cho Python 3.12 (`ImportError: undefined symbol: PyType_GetName`), khiến Qwen4 tự viết `fernet_compat` mất 14 phút và 2 tiến trình test cũ tranh `--parallel 1`. Sau `0af733e`, `D1` giảm từ `379s` xuống `24.985s` và `D2` xuống `23.47s`.

---

## 4. Reflection & Independent QA Findings (Ghi nhận hiện trạng, chưa sửa)

1. **`experience.seq1` trả `NO_ENTRY`**:
   - Kiểm tra `harness2/core/selection.py:402-505` và `/data/aiops-qwen4/harness_runs/proposer_audit/experience.seq1.8390fdc21c055242.response.md`: `selection.py` **không** bỏ qua `_distil` khi `chosen_tree_is_base=True`; thực tế OpenCode Proposer đã chạy `experience.seq1` (`156.7s`) và trả về `<edits></edits>\n\nNO_ENTRY` một cách trung thực vì `inv1` chọn `KEEP_BASE` (không có thay đổi harness để rút bài học).
2. **Các điểm kỹ thuật QA đã nêu (chưa sửa trong đợt nghiên cứu)**:
   - `runtime/harness_adapter.py:143-158`: `proc.wait(timeout=timeout)` đặt sau vòng đọc `stdout`, nên nếu tiến trình con mở stdout treo không đóng EOF thì timeout không cắt vòng đọc cho tới khi EOF.
   - `runtime/harness_adapter.py:251-253`: `delivered()` chỉ kiểm tra `answer.md` tồn tại và khác rỗng, chưa kiểm tra `result.json["ok"]` / `exit_code == 0`.
   - `runtime/harness_adapter.py:117-123` & `:196`: giới hạn `steps=16` ở `ChannelSpec` / `run_opencode_native`.
   - `runtime/web_server.py:341-348`: cắt lịch sử hội thoại `prior[-6:]` (mỗi message `[:1200]`) và dùng lại cùng đường dẫn `trajectories/{sid}_oc.jsonl` qua nhiều lượt trong cùng session.

---

## 5. Phương án cải thiện Native (Không sửa Core / Không thêm Runtime mới)

1. **Giữ `PROPOSER_CONCURRENCY=1` / `PHASE_WIDTH=1`** khi chạy `schedule.run_task` trên Strata `--parallel 1` (qua env hoặc cấu hình) để tránh 2 request OpenCode tranh 1 slot inference gây `attempts=2` (`480–567s`).
2. **Bật/điều chỉnh `--variant` hoặc `thinking` trên Strata** chỉ khi Owner duyệt thay đổi cấu hình launch (`compact-64k.json`), vì hiện tại OpenCode `--variant high` bị `transform.ts:405-417` bỏ qua đối với model `qwen*`.
3. **Dùng chế độ Web Chat OpenCode native cho tác vụ vận hành hằng ngày** (`23–25s`/tác vụ nhờ KV prefix cache hit `99.9%`), chỉ chạy `schedule.run_task` (PPC) theo batch ngoại tuyến khi cần cải tiến Harness².
