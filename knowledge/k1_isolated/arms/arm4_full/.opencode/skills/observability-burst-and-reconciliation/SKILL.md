---
name: observability-burst-and-reconciliation
description: "Phân tích log lớn, correlation/burst/fan-out, sweep-line, phân vị, reconciliation và phạm vi bằng chứng."
---

# Observability: thống kê trung thực, phân định nguyên nhân

Xác định log format, nguồn, epoch/timezone, coverage, mẫu số và định nghĩa metric. Dùng phân đoạn/streaming phù hợp; giữ nguyên dữ liệu gốc, không báo toàn tệp khi chỉ sample. Kiểm tra parser trên ví dụ rồi đối soát physical/data/invalid records, duplicate, retry và status buckets.

- **Latency:** chọn rõ quantile (nearest-rank hoặc linear type7), số mẫu, quần thể và missing/incomplete. Không đánh đồng p99, max, trung bình hoặc SLO.
- **Burst:** dùng intervals [start,end) hợp lệ, cùng clock; quy định cách tính request 0ms (không có duration đo được) và ties. Kiểm tra min/final active, reject negative duration; không gán cứng kết quả. RPS trung bình không phản ánh burst; client IP dùng chung NAT không nhất thiết là một phiên.
- **Fan-out:** đối chiếu request/trace/session và waterfall; cửa sổ theo workload thực. Tách client request với upstream attempt và retry. Tách traffic synthetic/long polling nếu có phân loại đáng tin, vẫn báo đủ tổng.
- **RCA:** timer và proxy log cho biết pha, không tự chứng minh dòng code hoặc SQL gốc; truy xuất trace/ứng dụng khi phép đo chưa đủ.

Hạn chế CPU/RAM/I/O trên máy đang tải; phân tích ở workspace được phép, giữ DLP. Tự chọn cách viết/test/debug script theo dữ liệu, không ép sửa theo một kỹ thuật.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-05, EXP-INFRA-09, EXP-INFRA-15 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/haproxy_nginx_log_forensics.py.
