Hai kiểm tra đều pass, kèm bằng chứng thực tế:

**Nginx `:18080/health`** → HTTP **200** (healthy)
```
HTTP_CODE:200
{"status": "ok", "service": "lab-infra-api", "time": 1797813133.2398648}
```

**PostgreSQL `ep_c9ae9c17` (db `opslab_pg`)** → `SELECT count(*) FROM services` = **4**
```
columns: ["count"]
rows:    [["4"]]
row_count: 1 | truncated: false | elapsed_s: 0.075
```

Tóm tắt: Nginx `ok` (200), bảng `services` có **4** dòng.

TOK_P1_T1_C1