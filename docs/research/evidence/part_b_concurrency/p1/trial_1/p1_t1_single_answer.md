Nginx :18080 qua SSH trả kết nối thất bại (exit 7). Thử endpoint direct và tìm token:

**Kết quả kiểm tra:**

1. **Nginx `:18080/health`** — endpoint direct `ep_a83c711a`: `status: ONLINE`, HTTP **200**, body `{"status": "ok", "service": "lab-infra-api", ...}`. (Lưu ý: gọi curl qua SSH `ep_42d07b7a` trả exit 7/connection refused từ trong container — endpoint HTTP direct là nguồn kiểm chứng đúng.)

2. **PostgreSQL `ep_c9ae9c17`** — `SELECT count(*) FROM services;` → **4** rows (exit ok, 0.093s).

TOK_P1_T1_S