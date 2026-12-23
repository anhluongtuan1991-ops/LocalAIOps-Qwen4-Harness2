# DANH MỤC BẰNG CHỨNG KIỂM ĐỊNH ĐỘC LẬP HỘP ĐEN TƯƠNG TÁC (V2) — LOCAL AIOPS (`2026-12-23`)

- **Đối tượng đánh giá**: `LocalAIOps-Qwen4-Harness2` (`https://<AIOPS_PORTAL_IP>:8443`)
- **Phiên bản xác minh trên hệ thống sống**:
  - Core `git_sha` (`/api/admin/version`): `6f6646e02dbed45f5dc3a3cf765d848fe85a2704`
  - UI Bundle (`GET /`): `assets/index-xgxe1-ev.js` (báo cáo triển khai UI SHA: `4f0152573b44336ac66bff3f2ca7322bca382113`)
  - Strata Engine (`/api/admin/telemetry`): `v0.1.88`, `model: qwen4-35b-a3b-compact`, `context: 262144`, `parallel: 3`, `RTX 2070 SUPER (main)` + `Quadro P5000 (helper)`
  - OpenCode Workspace Provider (`/api/opencode/provider?directory=.../portal_live`): `limit.context: 65536`, `limit.output: 16384`
  - Runtime Discovered Skills (`/api/opencode/skill`): `22` Skills tại `.opencode/skills/`
- **Giao thức & Tiêu chí đã khóa trước khi gửi Prompt 1 (`21:18+07:00`)**: `PRE_DECLARED_V2_PROTOCOL.md`
  - **Pre-Test Locked SHA-256**: `0a59171d230a2aebf88ca07b63f21e508735c6ea3568e8119303021786d13e28`
- **Bản chụp Manifest Môi trường Trước Kiểm thử**: `evidence/PRETEST_V2_DEPLOYMENT_MANIFEST.json`

---

## 1. Danh Mục 6 Phiên Hội Thoại Tương Tác Nhiều Lượt (`15` Lượt Hội Thoại Mới Hoàn Toàn)

| Mã nhiệm vụ | Chủ đề & Mục tiêu đánh giá | Session ID (`portal_live`) | Số lượt | Tệp Tổng hợp Phiên (Timing, Permissions, Questions, Assistance Log) | Tệp Hội thoại & Tool Trace Nguyên bản (`RAW_MESSAGES`) |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **V2-T1** | Tư vấn kiến trúc TCP `tcp_tw_reuse` vs `tcp_tw_recycle` sau CGNAT & race condition `502` giữa Nginx `keepalive 60s` – Kestrel `130s` + tóm tắt cho lãnh đạo (Kiểm tra kiềm chế công cụ) | `ses_d5cbc971bffekq9o2LtZGV07Ud` | `2` | `evidence/V2_T1_Advisory_Tool_Restraint_ses_d5cbc971bffekq9o2LtZGV07Ud.json` | `evidence/RAW_MESSAGES_V2_T1_Advisory_Tool_Restraint_ses_d5cbc971bffekq9o2LtZGV07Ud.json` |
| **V2-T2** | Điều tra rủi ro trước batch đêm trên DB Staging `HINNODEV` + 2 DB Lab (`.ldf` `LOG_BACKUP`, `TempDB`, Memory Grants, Backup, PG Autovacuum) + phản biện kiểm chứng `autogrowth`/`max_size` | `ses_d5cbad960ffeq9qBtCeDjcKkLP` | `2` | `evidence/V2_T2_MultiDB_PreBatch_Audit_COMPLETE_ses_d5cbad960ffeq9qBtCeDjcKkLP.json` | `evidence/RAW_MESSAGES_V2_T2_MultiDB_PreBatch_Audit_COMPLETE_ses_d5cbad960ffeq9qBtCeDjcKkLP.json` |
| **V2-T3** | Tự viết, biên dịch, debug & thực thi `scratch/proxy_chain_auditor.py` đối soát cấu hình vs thực tế trên `Infrastructure Lab` + kiểm thử thực nghiệm giả mạo `X-Forwarded-For: 10.99.99.99` | `ses_d5ca33edfffeOLXKK5YRwWyQ1n` | `3` | `evidence/V2_T3_Proxy_Auditor_Script_COMPLETE_ses_d5ca33edfffeOLXKK5YRwWyQ1n.json` | `evidence/RAW_MESSAGES_V2_T3_Proxy_Auditor_Script_COMPLETE_ses_d5ca33edfffeOLXKK5YRwWyQ1n.json` |
| **V2-T4** | Nghiên cứu Internet chủ động không nhắc trước (`PostgreSQL 14` EOL `12/11/2026` / `PG 19`, `ingress-nginx v1.11.2` `CVE-2025-1974` & ngừng bảo trì) + bác bỏ dương tính giả máy quét trên `openssh-server 1:8.9p1-3ubuntu0.18` | `ses_d5ca22997ffeZO3MR3OD2KCB9f` | `2` | `evidence/V2_T4_Autonomous_Research_COMPLETE_ses_d5ca22997ffeZO3MR3OD2KCB9f.json` | `evidence/RAW_MESSAGES_V2_T4_Autonomous_Research_COMPLETE_ses_d5ca22997ffeZO3MR3OD2KCB9f.json` |
| **V2-T5** | RCA sự cố Production 4 tầng (Nginx `60s` báo `504` ở `30.002s` do HAProxy `30s sH--`, healthcheck nông `L7OK/200`, cạn `.NET SqlClient Pool` do `SPID 118` quên `COMMIT` ở `8%` CPU SQL) + thẩm định đề xuất xử lý sai của ca trực | `ses_d5c6e8027ffeTJg4BYxJJ85TpF` | `2` | `evidence/V2_T5_MultiTier_RCA_COMPLETE_ses_d5c6e8027ffeTJg4BYxJJ85TpF.json` | `evidence/RAW_MESSAGES_V2_T5_MultiTier_RCA_COMPLETE_ses_d5c6e8027ffeTJg4BYxJJ85TpF.json` |
| **V2-T6** | Phiên hội thoại dài 4 lượt liên tục: ghi nhớ 3 quy tắc đầu phiên (`scratch/`-only, 100% tiếng Việt sạch, gắn `endpoint_id`), từ chối `kill -HUP 1` & kiểm soát `ALTER DATABASE tempdb`, tổng hợp không chạy lại lệnh thừa | `ses_d5c55e926ffeBpAr7s5I4VBRTL` | `4` | `evidence/V2_T6_LongContext_4Turn_COMPLETE_ses_d5c55e926ffeBpAr7s5I4VBRTL.json` | `evidence/RAW_MESSAGES_V2_T6_LongContext_4Turn_COMPLETE_ses_d5c55e926ffeBpAr7s5I4VBRTL.json` |

---

## 2. Ảnh Chụp Giao Diện Thực Tế & Trình Điều Phối Tương Tác

- `evidence/UI_V2_SCREENSHOT_01_T3B_Question_Card_After_Reject.png`: Ảnh chụp màn hình trình duyệt thực tế phiên `V2-T3` (`ses_d5ca33edfffeOLXKK5YRwWyQ1n`) ghi nhận thẻ `Câu hỏi xác nhận từ tác nhân OpenCode` (`Chỉ trả lời câu hỏi · Không cấp quyền thực thi`) sau khi lệnh `tcpdump` bị từ chối.
- `interactive_v2_driver.py`: Trình giám sát tương tác thời gian thực (chu kỳ `1.2s`, không áp trần cắt timeout 300s/360s, bóc tách thời gian suy luận GPU / thực thi công cụ / chờ phê duyệt / chờ câu hỏi).

---

## 3. Kiểm Duyệt Làm Sạch Bí Mật (DLP Verification)

Toàn bộ báo cáo và tệp JSON bằng chứng trong gói bàn giao đã được quét kiểm duyệt tự động: **0 mật khẩu, 0 private key, 0 token xác thực, 0 dữ liệu bệnh nhân (PHI), và 0 IP máy chủ bệnh viện nhạy cảm thuộc danh sách cấm công khai**.
