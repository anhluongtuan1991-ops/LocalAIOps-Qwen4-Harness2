---
name: docker-bluegreen-and-cotenant-safety
description: "Điều tra Docker đồng cư, sai đích DB, bridge/DNS, host port/NAT, nâng cấp container có trạng thái và kiểm định blue-green có rollback."
---

# Docker: đúng danh tính, đúng biên, đúng trạng thái

Khi mất dữ liệu/502 sau deploy hoặc cần nâng cấp, trước hết xác minh container, network, volume, host port và đích DB thực theo Inventory. Không coi host:port, tên DB gần giống hoặc image tag là danh tính. Kiểm tra `docker ps`, inspect/network, socket và NAT theo backend firewall đang dùng; tránh quét/chạm container dự án khác.

- **Sai kết nối:** default bridge khác user-defined bridge; kiểm tra DNS service, routing thực và trạng thái upstream, không gán cố định IP tạm. Published port có thể không có docker-proxy trong ss. Truy vấn metadata DB đúng endpoint/phạm vi; DB rỗng chưa chứng minh mất dữ liệu.
- **Hạ tầng:** nếu firewall/SELinux chặn, đối chiếu AVC và rules thực; không tắt bảo vệ. Kiểm tra storage driver/xfs feature nếu liên quan.
- **Cắt chuyển:** xác định dữ liệu đồng bộ nhất quán (SQLite backup hợp lệ, DB chính sách phù hợp), volume/mount, symlink chứng chỉ, include và assets. Xác minh cấu hình, giao dịch/readiness và khả năng rollback, kể cả thay đổi phát sinh sau bản sao. Không mặc định tạo môi trường staging hoặc dùng cổng cụ thể.

Chọn cách đổi phiên bản theo tải/kiến trúc, chỉ thực thi thay đổi được Owner duyệt. Không prune volume, dừng container ngoài scope, ghi đè/restore khi chưa xác minh đúng danh tính. Kiểm chứng backup có thể phục hồi, không chỉ file >0 byte.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-03, EXP-INFRA-07 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/docker_bluegreen_parity_checker.py; scripts/infra/linux_storage_and_port_auditor.py.
