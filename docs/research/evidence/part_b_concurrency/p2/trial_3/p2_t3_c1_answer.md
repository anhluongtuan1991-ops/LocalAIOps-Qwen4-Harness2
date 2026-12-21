Kết quả kiểm tra (bằng chứng thực tế):

**1. Nginx `:18080/health`** — `inventory test ep_a83c711a`:
- `status: ONLINE`, `HTTP 200`
- Body: `{"status": "ok", "service": "lab-infra-api", ...}` → healthy

**2. PostgreSQL `ep_c9ae9c17`** — `SELECT count(*) FROM services;`:
- `ok: true`, kết quả `count = 4` (0.088s)

TOK_P2_T3_C1