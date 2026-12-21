# Library — aiops

Each entry is an earlier task in THIS domain whose harness was chosen, stored with its FULL component tree and why it was picked. Browse this index, then open the entries that look relevant to the matter in front of you.

## `harnesses/ses_051a9acd7181/`
- harness: `harnesses/ses_051a9acd7181/harness/` — always-on edits only; 859 always-on chars
- why:     `harnesses/ses_051a9acd7181/EXPERIENCE.md`
- cue:     Khi cần probe nhanh trạng thái HAProxy backend (stats endpoint qua curl) và xác nhận vai trò primary/standby của PostgreSQL trong lab-infra (lab-pg), đặc biệt khi URL chứa dấu `;` như `/stats;csv`.

## `harnesses/ses_a9a74ddcfe76/`
- harness: `harnesses/ses_a9a74ddcfe76/harness/` — always-on edits only; 3,458 always-on chars
- why:     `harnesses/ses_a9a74ddcfe76/EXPERIENCE.md`
- cue:     Khi audit PostgreSQL qua catalog (pg_settings, pg_class, pg_stat_user_tables/indexes) để đánh giá cấu hình bộ nhớ và quyết định có cần VACUUM/ANALYZE hay không, đặc biệt trên DB nhỏ/lab chưa từng chạy vacuum.

## `harnesses/ses_b3e5fe1bf905/`
- harness: `harnesses/ses_b3e5fe1bf905/harness/` — always-on edits only; 1,603 always-on chars
- why:     `harnesses/ses_b3e5fe1bf905/EXPERIENCE.md`
- cue:     Khi chạy health-check thực tế cho nhiều môi trường lab từ container AIOps (lab-infra qua SSH/Nginx/HAProxy, lab-mssql qua sqlcmd, lab-pg qua psql) và cần xác minh bằng chứng thật trước khi ghi báo cáo — đặc biệt khi SSH tới host lab yêu cầu mật khẩu nhưng sshpass/expect không có sẵn trong container.
