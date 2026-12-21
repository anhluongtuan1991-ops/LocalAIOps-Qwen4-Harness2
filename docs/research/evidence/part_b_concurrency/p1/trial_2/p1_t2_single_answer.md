Kết quả kiểm tra (thực thi qua `runtime.inventory exec`):

1. **Nginx `:18080/health`** — HTTP 200 OK, body: `{"status": "ok", "service": "lab-infra-api", "time": 1797813208.06}` → Nginx healthy.
2. **PostgreSQL `ep_c9ae9c17`** — `SELECT count(*) FROM services;` → `4`.

TOK_P1_T2_S