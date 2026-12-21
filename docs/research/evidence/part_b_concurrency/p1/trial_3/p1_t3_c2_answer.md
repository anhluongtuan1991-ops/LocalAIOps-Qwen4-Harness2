Endpoint `ep_46130481` là HAProxy (:18081) — cần kiểm tra đúng Nginx `ep_a83c711a` (:18080):

Kết quả kiểm tra:

1. **Nginx `:18080/health`** (ep_a83c711a): `status=ONLINE`, `HTTP 200` — chạy bình thường. (Lưu ý: `ep_46130481` là HAProxy :18081, không phải Nginx.)
2. **PostgreSQL** (ep_c9ae9c17): `SELECT count(*) FROM services;` → `4` dòng (ok=true, 0.096s).

TOK_P1_T3_C2