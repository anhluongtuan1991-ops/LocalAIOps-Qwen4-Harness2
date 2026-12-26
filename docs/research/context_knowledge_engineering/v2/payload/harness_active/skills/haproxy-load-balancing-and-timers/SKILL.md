---
name: haproxy-load-balancing-and-timers
description: "Điều tra HAProxy theo timer TR/Tw/Tc/Tr/Ta, termination state, queue/node, health check, giao thức HTTP và phân vùng batch."
---

# HAProxy: phân rã độ trễ và phân biệt node lỗi

Xác nhận mode/version/log format và tuyến thực. Đọc show info/stat/errors (quyền phù hợp) và log theo phạm vi, nhóm theo frontend/backend/server/status/termination state. Không lấy health 200 hoặc trung bình chung làm bằng chứng mọi request khỏe.

- **Timer:** phân biệt thời gian nhận request, queue (Tw), connect (Tc), response header (Tr), tổng (Ta); bỏ giá trị không hợp lệ khỏi từng quần thể và ghi số mẫu. `+Ta` là log sớm, không cùng tổng tải xong. Queue cao có thể do capacity, Tr cao do backend hoặc giao tiếp; đối chiếu saturation và timeout.
- **502 nhanh/chỉ một node:** xem show errors, protocol/framing và request GET tương đương kích thước/encoding; HEAD/health không loại trừ lỗi body. Phân biệt HTTP/1.1 chunked và HTTP/2.
- **Health flaps:** đọc thời gian check, fall/rise, inter, timeout, match status và lịch sử transition; TCP check không kiểm tra logic HTTP. Không mặc định timeout 2s/10s.
- **Batch:** kiểm tra thành phần gốc, route/ACL, timeout theo SLO và capacity. Sidecar là một lựa chọn, không phải mặc định.

Dùng probe được phép có tải thấp, không tự disable/set weight/reload. Chỉ đề xuất thay đổi sau khi xem tác động node còn lại và rollback.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-02, EXP-INFRA-05, EXP-INFRA-09, EXP-INFRA-14 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/haproxy_nginx_log_forensics.py; scripts/infra/http11_chunked_gzip_inspector.py.
