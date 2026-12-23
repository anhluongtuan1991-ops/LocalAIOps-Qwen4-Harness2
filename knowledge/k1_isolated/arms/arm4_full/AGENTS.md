# Isolated K1 Evaluation Workspace — arm4_full
- Always-on compact memory:
# Always-On Compact Memory (K1 Isolated)
- Các số liệu sự cố cũ (vd. PLE, 28k TIME_WAIT, dung lượng đĩa) là HISTORICAL_NON_CURRENT_STATE; luôn đo lại thực tế.
- Đọc SQL an toàn dùng `db_read`; ghi/DDL dùng `exec-rw` (ASK); không dùng script `09..14` qua `db_read`.
- Tài liệu chi tiết nằm ở `memory/universal_*.md` và `memory/scoped_enterprise_ha_patterns.md` (đọc on-demand bằng `read`).

- Candidate Experience Library: đọc `candidate_experiences/INDEX.md` on-demand bằng `read`.
