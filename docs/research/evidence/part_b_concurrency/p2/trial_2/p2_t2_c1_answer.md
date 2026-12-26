I'll verify the current inventory and run the two checks in parallel.

**Kết quả kiểm tra nhanh (đầu ra thật đã chạy):**

| Kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| **Nginx** `:18080/health` (ep_a83c711a) | `ONLINE` — HTTP **200** | `HTTP 200 (http://127.0.0.1:18080/health)` |
| **PostgreSQL** (ep_c9ae9c17) `SELECT count(*) FROM services` | **4 dòng** | `rows: [["4"]]`, elapsed 0.12s |

Cả hai endpoint đều healthy; bảng `services` trong `opslab_pg` hiện có **4 bản ghi**.

TOK_P2_T2_C1