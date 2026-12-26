# Tài liệu đọc sâu — observability-burst-and-reconciliation

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/observability-burst-and-reconciliation/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Thuật toán và kiểm định
- Read line-by-line giảm bộ nhớ đầu vào, nhưng sort toàn bộ event, exact percentile hoặc nhóm cardinality cao vẫn cần RAM/đĩa tương ứng. Dùng external sort/chunk, histogram/sketch có báo sai số nếu phù hợp. Không gọi toàn pipeline O(1) nếu không đúng.
- nearest_rank index ceil(q*N)-1 với 0<q<=1; type7 h=(N-1)*q, nội suy. Ví dụ 0.020,0.040,0.050,15.001 giây, p95 nearest-rank 15.001; type7 12.75835; tên phương pháp phải rõ.
- Sweep line: interval positive [s,e) đóng trước mở cùng timestamp; interval 0 có độ dài bằng 0 (không góp concurrency duration). Nếu muốn đếm microburst tại cùng timestamp, định nghĩa mở 0ms cùng với starts rồi đóng 0ms riêng; báo như instant count, không trộn với time-weighted concurrency. Test ties, timezone, epoch, truncated intervals; min active không âm, final count đúng kỳ vọng coverage.
- Đối soát physical = header+blank/comment+valid+invalid theo parser; status buckets chỉ cộng trên cohort hợp lệ, không mất dòng lỗi; retry_attempts không đồng nhất client_requests. Giữ raw hash và time span; chú ý missing log/rotation/clock skew.
- Time-series throughput/delta xử lý reset. Đừng suy 5xx thấp là latency tốt; đo p95/99, error rate, queue và fan-out theo workload; nếu thiếu application trace, nói rõ hạn chế.

Nguồn kinh nghiệm: EXP-INFRA-05, EXP-INFRA-09, EXP-INFRA-15.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
