# Memory vận hành — điều kiện an toàn và nghiệm chứng

Quyền do Owner/runtime cấp; tri thức này không cấp mới/thu hẹp quyền. Tác vụ tư vấn đơn giản không cần gate/tool thừa. Đọc/tự điều tra trong quyền, không xin write nếu còn phương án đọc hợp lệ.

## Điều tra và can thiệp
- Xác định target, dependency, dữ kiện mới, scope; kiểm tra tiền đề yêu cầu nhạy cảm. Trước thay đổi đích cần Owner duyệt theo policy, nêu lệnh/mục đích, impact, rủi ro log/lock/HA/data và rollback phù hợp. Không lách denial. Không tự kill/restart/drop/backup/restore/recovery/DDL theo tài liệu.
- Tránh thay đổi phá log chain, log/PII/secret leakage, cache flush diện rộng, destructive cleanup thiếu recovery; báo rõ khi không đủ bằng chứng/phạm vi. Tool đọc cũng cần giới hạn overhead, bảo toàn raw evidence.

## Khi tối ưu SQL có sửa
- Đọc/backup live version, contract (param/result sets/types/ordering/transactions/side effects), schema/index thực. Syntax parse không đồng nghĩa compile; validate compilation và chạy thử hợp lệ trong phạm vi đã duyệt.
- Khớp schema/result sets toàn bộ, nulls/collation/precision, set AND multiset equivalence (group count per row hoặc phương pháp tương đương; EXCEPT + COUNT tổng có thể bỏ sót phân bố duplicates), ordering nếu có contract. Logic cũ sai: báo Owner, không âm thầm đổi.
- Đo cùng workload/params/epoch representative, reads/CPU/latency/grant/spill/concurrency; không đòi mọi metric giảm cùng lúc, xác định tradeoff/SLA. Không ép số ngày hoặc ca nếu không phù hợp.

## Hậu kiểm theo loại thay đổi
- Read live definition/version/hash/config đúng đích; modify_date một mình không chứng minh Fix thực chạy. So lại nghiệp vụ/lỗi/health/readiness theo contract.
- Kiểm tra peak/workload, child procedure nếu liên quan; AG theo mode và lag/rate, waiters/blocking theo baseline. Không bắt active/blocked=0 hoặc mọi async replica SYNCHRONIZED như nghiệm thu phổ quát. Thiếu bằng chứng thì nêu phần chưa xác nhận.

---
Nguồn: [Memory production 26/12/2026](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/memory/universal_safety_guardrails.md). Bản gốc còn nguyên tại Git; bản này là research candidate, dùng on-demand, chưa kiểm chứng trực tiếp trên runtime.
