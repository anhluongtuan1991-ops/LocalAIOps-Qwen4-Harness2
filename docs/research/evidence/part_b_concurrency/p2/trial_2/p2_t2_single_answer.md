**Kết quả kiểm tra:**
- **Nginx** `http://127.0.0.1:18080/health`: HTTP **200 OK** — `{"status": "ok", "service": "lab-infra-api"}`
- **PostgreSQL** `ep_c9ae9c17` — `SELECT count(*) FROM services;` → **4** (bảng services có 4 dòng)

TOK_P2_T2_S