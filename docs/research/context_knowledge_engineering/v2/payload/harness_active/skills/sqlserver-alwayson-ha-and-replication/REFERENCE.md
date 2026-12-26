# Tài liệu đọc sâu — sqlserver-alwayson-ha-and-replication

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-alwayson-ha-and-replication/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## DMV và điều kiện
- sys.availability_groups, sys.availability_replicas, sys.dm_hadr_availability_replica_states, sys.dm_hadr_database_replica_states. Một DMV trên Secondary có thể chỉ thấy local row; kiểm tra identity và cơ chế DMV. Queue size KB; rate KB/s, last_commit_time, synchronization_state_desc, is_suspended, suspend_reason_desc, low_water_mark_for_ghosts nếu version hỗ trợ.
- Phân biệt log send, harden và redo; Synchronous commit đợi hardening chứ không đảm bảo mọi redo tức thì. Queue = 0 không chứng minh hot standby có mọi dịch vụ/metadata hoặc không có snapshot watermark pinning.
- Kiểm kê database membership qua sys.databases replica_id và catalog AG theo scope; DB local, master/msdb, jobs/logins/linked servers không tự đồng bộ chỉ vì DB nghiệp vụ ở AG. Không ghi lên Secondary database read-only.
- File growth/add file/restore/reseed cần kiểm tra path, dung lượng và chính sách trên mọi replica chịu ảnh hưởng. Không đặt redo queue 16 MB tuyệt đối; chọn headroom và stop conditions theo baseline, RPO/RTO, rate và thời gian.
- Khi báo failover, xác minh WSFC/quorum/listener và role mới; không tiến hành forced failover khi chưa thẩm định mất dữ liệu và Owner phê duyệt.

Nguồn kinh nghiệm: EXP-SQL-01, EXP-SQL-09, EXP-SQL-10, EXP-SQL-12, EXP-SQL-15, EXP-SQL-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
