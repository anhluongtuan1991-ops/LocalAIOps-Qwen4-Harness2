Kết quả kiểm tra:

- **Nginx `:18080/health`**: HTTP 200 — `{"status": "ok", "service": "lab-infra-api", ...}` (đang UP)
- **PostgreSQL `ep_c9ae9c17`**: `SELECT count(*) FROM services` → **4** dòng (exit ok, 0.111s)

TOK_P2_T2_C2