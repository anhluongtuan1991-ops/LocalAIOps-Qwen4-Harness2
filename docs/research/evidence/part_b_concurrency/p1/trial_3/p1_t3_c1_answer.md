**Kết quả kiểm tra (đã chạy lệnh thực tế):**

1. **Nginx `:18080/health`** — `curl` trả **HTTP 200**:
   ```json
   {"status": "ok", "service": "lab-infra-api", "time": 1797813411.097699}
   ```
2. **PostgreSQL `ep_c9ae9c17`** — `python3 -m runtime.inventory exec ep_c9ae9c17 "SELECT count(*) FROM services;"` → `rows: [["4"]]`, tức **count(*) = 4** (row_count=1, elapsed 0.07s).

TOK_P1_T3_C1