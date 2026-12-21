- **Nginx** `:18080/health` → HTTP 200, body: `{"status": "ok", "service": "lab-infra-api", "time": 1797813113.3679283}`
- **PostgreSQL** `ep_c9ae9c17` → `SELECT count(*) FROM services;` trả về **4**

TOK_P1_T1_C2