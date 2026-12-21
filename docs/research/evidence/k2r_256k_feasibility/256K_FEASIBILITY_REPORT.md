# Báo cáo Khảo sát Khả thi Context 256K (Read-Only Audit + Staged Profile)

> **Trạng thái thực thi:** **STOP 256K EXECUTION (Chờ Owner phê duyệt bảo trì & restart Strata)**  
> Theo chỉ thị K2-R, không tự ý sửa config đang chạy (`compact-64k.json`), không restart Strata `:8080`, và không chạy engine thứ hai đồng thời trên RTX 2070 SUPER.

---

## 1. Kiểm kê Runtime & Phần cứng Hiện hành (Verified Read-Only 2026-12-21 17:13 +07:00)

- **Strata Engine Binary:** `/home/anhlt/.local/share/strata/components/shapes/q4_lite/engine/0.1.84-linux-x86_64-cuda-cuda12/strata` (wrapper `0.1.85`)
- **Active Config:** `/home/anhlt/.local/state/strata/launch/compact-64k.json`
- **Active Flags:** `--kv-grow --prefill 4096 --kv int8 --max-context 65536 --conversation-cache-mib 24576 --conversation-cache-slots 12 --conversation-cache-min-tokens 2000 --mtp .../mtp/rt --spec 3 --spec-long-ctx 3072` (`--parallel 1`, `effort: high`, `thinking: on`)
- **Server `/v1/models`:** `id: qwen4-35b-a3b-compact`, `max_model_len: 65536`, `limit: { context: 65536, output: 65528 }`
- **OpenCode `v1.14.18` (`/home/anhlt/.config/opencode/opencode.json`):** `limit: { context: 65536, output: 16384 }`
  - Theo `session/overflow.ts`: `COMPACTION_BUFFER = 20_000`, `usable = context - maxOutputTokens(16384) = 49,152` tokens (ở 64K) và `245,760` tokens (nếu đặt `context: 262144, output: 16384`).
- **Model Metadata (`Compact.gguf` GGUF v3, SHA-256 source `a526dff7752830409c256966110274f023560218d2ce7bb8872e826f0638adf4`):**
  - `general.architecture = qwen4exp`
  - `qwen4exp.context_length = 1048576` (**Hỗ trợ gốc tới 1M context**)
  - `qwen4exp.block_count = 40`, `qwen4exp.full_attention_interval = 4` (chỉ **10** layer full attention, 30 layer SSM)
  - `qwen4exp.attention.head_count_kv = 2`, `key_length = 256`, `value_length = 256`
- **Tài nguyên thực tế trên `10.176.69.41`:**
  - **GPU 0 (RTX 2070 SUPER 8 GiB):** `7,217 / 8,192 MiB` đang sử dụng (`strata` chiếm `7,176 MiB`; trống `975 MiB`). Trong đó khi khởi động: `expert cache = 2,831 slots (3.36 GiB VRAM)`, `630 MiB VRAM` trống sau khi nạp weights + MTP (`395 MiB`) + dense (`1,772 MiB`).
  - **GPU 1 (Quadro P5000 16 GiB):** `7 / 16,384 MiB` (**OFF**).
  - **RAM hệ thống:** `64,284 MiB` total, `18,393 MiB` used, **`33,419 MiB` available** (`conversation-cache-mib` hiện chiếm tới `24,576 MiB` khi đầy 12 slots).
  - **Swap:** `8,191 MiB` (`/swap.img`, `649 MiB` used).
  - **Disk:** `/data` còn trống `399 GiB` (68% used), `/` còn trống `50 GiB` (48% used).

---

## 2. Phân tích Khả thi 256K (`--max-context 262144`) trên Phần cứng Hiện tại

### 2.1. Tính toán KV Cache trên RTX 2070 SUPER 8 GiB (`--kv int8 --kv-grow`)
Từ log thực tế của chính engine `0.1.84` (`compact-64k.engine.log`):
- `strata: K/V grown to 40960 cells (0.47 GiB); the expert cache gave 73 slots for it`
- Chi phí KV thực đo với `--kv int8`: `0.47 GiB / 40,960 cells ≈ 12.0 KiB / token`.
- **Tại 64K (`65,536` tokens):** `~0.75 GiB` VRAM.
- **Tại 256K (`262,144` tokens):** `~3.01 GiB` VRAM.
- **Đánh giá VRAM:** Với `--kv-grow`, `expert cache` đang giữ **`3.36 GiB` (`2,831` slots)** trên RTX 2070 SUPER. Khi một phiên đạt mức 256K, `--kv-grow` sẽ mượn tối đa `~3.01 GiB` từ `expert cache`, vẫn nằm gọn trong `3.36 GiB` VRAM (còn lại ~290 expert slots trên GPU, phần miss chạy trên 26 CPU pool workers AVX2 + 33.4 GiB RAM).
- **Rủi ro hiệu năng ở 256K:**
  1. Khi KV phình lên `2–3 GiB`, tỷ lệ `expert cache hit` trên GPU sẽ giảm mạnh (từ ~76% xuống thấp hơn đáng kể) $\rightarrow$ decode chậm đi do CPU/PCIe (`6.1 GB/s`) offload nhiều hơn.
  2. `conversation-cache` (`24,576 MiB` RAM) nếu park các phiên 100K–256K sẽ nhanh chóng lấp đầy 1–2 slots lớn và tăng áp lực RAM (hiện `available = 33.4 GiB` vs budget `24 GiB`, floor `2.56 GiB`).

### 2.2. Kết luận Khả thi & Lý do Phải Dừng Chờ Duyệt
1. **Về kỹ thuật:** Model `Qwen4-35B-A3B-Compact` (`context_length = 1,048,576`) và Strata `0.1.84` (`--kv-grow --kv int8 --max-context 262144`) **có khả năng hỗ trợ 256K** trên RTX 2070 SUPER 8GB + 64GB RAM.
2. **Bắt buộc Restart:** Thay đổi `--max-context` từ `65536` lên `262144` **bắt buộc phải restart Strata `:8080`** (và cập nhật tạm thời `limit.context` trong `opencode.json` kèm `/instance/dispose` trên `:4096`). Không thể chạy engine thứ hai song song vì RTX 2070 SUPER đã dùng `7,217 / 8,192 MiB`.

---

## 3. Profile Cô lập & Phương án Bảo trì (Trình Owner Phê duyệt Riêng)

- **Profile cô lập đã chuẩn bị (chưa áp dụng):** `docs/research/evidence/k2r_256k_feasibility/compact-256k.json` (giữ nguyên model, quant, `--kv int8`, `--kv-grow`, `--conversation-cache-mib 24576`, `effort: high`, `thinking: on`, `Parallel=1`, `Quadro P5000 OFF`; chỉ đổi `--max-context 262144`).
- **Quy trình thực hiện khi được Owner duyệt cửa sổ bảo trì (~2–3 phút downtime):**
  1. **Backup:** Sao lưu `/home/anhlt/.local/state/strata/launch/compact-64k.json` và `/home/anhlt/.config/opencode/opencode.json` ra `/data/aiops-qwen4/backups/`. (Dữ liệu SQLite `opencode-local.db`, `sessions.db`, `LongTermMEMORY.md` không bị ảnh hưởng.)
  2. **Switch sang 256K test:** Dừng `serve.server` (`pid 64621`), khởi chạy Strata với `compact-256k.json` (`--parallel 1`), cập nhật `opencode.json` `context: 262144` + `POST /instance/dispose`.
  3. **Kiểm chứng paired 64K vs 256K:** Chạy 1 short task + 1 long multi-file/multi-turn synthetic task thực sự vượt >64K input (100K–160K tokens) để đo KV/VRAM/RAM/swap/prefill/decode/compaction thực tế.
  4. **Rollback ngay sau test:** Phục hồi `compact-64k.json` và `opencode.json` bản gốc, restart Strata về `64K` baseline và xác nhận `/health` + `/v1/models` (`65536`).
- **Ngưỡng an toàn dừng khẩn cấp:** Nếu `MemAvailable < 4,096 MiB`, swap tăng > `2,048 MiB`, hoặc Strata OOM khi khởi động/prefill $\rightarrow$ rollback ngay về `compact-64k.json`.
