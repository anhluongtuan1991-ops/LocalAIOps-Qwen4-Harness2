# Reference 04 — Cơ chế Nội tại Lưu trữ LOB, Vòng tròn VLF Transaction Log & Đồng bộ AlwaysOn HA

## 1. Cấu trúc Vật lý Trang Cấp phát và Lý do GAM X-Ray Đọc 100 GB Chỉ Tốn `< 300 KB`
Mỗi file dữ liệu SQL Server (`.mdf` / `.ndf`) là một mảng liên tiếp các trang **`8 KB`** đánh số từ `0`:
- **Trang `0`**: File Header.
- **Trang `1` (và lặp lại mỗi `8,088` trang)**: **PFS (Page Free Space)** — theo dõi mức đầy và cờ Ghost/IAM/Mixed của từng trang đơn lẻ.
- **Trang `2` (và lặp lại mỗi `511,232` trang $\approx 3.9004\text{ GB}$)**: **GAM (Global Allocation Map)** — dùng 1 bit cho mỗi **Extent** (`8` trang = `64 KB`):
  - `Bit = 1` (`NOT ALLOCATED`): Extent hoàn toàn trống.
  - `Bit = 0` (`ALLOCATED`): Extent đang được sử dụng (Uniform hoặc Mixed).
- **Ý nghĩa vận hành cho DBA**: Thay vì quét dữ liệu để biết phần đuôi file `.mdf` nặng `340 GB` có bao nhiêu dữ liệu thực cần di dời khi `DBCC SHRINKFILE`, việc đọc chỉ ~25 trang GAM cuối (`25 * 8 KB = 200 KB`) cho bản đồ mật độ cấp phát chính xác từng Extent mà không gây bất kỳ áp lực I/O nào lên hệ thống sản xuất.

---

## 2. Sự tương tác giữa `LOB_DATA`, AlwaysOn Readable Secondary và `low_water_mark_for_ghosts`
Khi một Database nằm trong cụm **AlwaysOn Availability Group có cấu hình Readable Secondary** (`ALLOW_CONNECTIONS = ALL` hoặc `READ_ONLY`):
1. SQL Server tự động gắn thêm **14-byte Row Versioning Tag** vào các bản ghi trên Primary để các truy vấn đọc trên Secondary chạy dưới chế độ Snapshot Isolation mà không chặn luồng Redo.
2. Khi chạy `DELETE`, làm rỗng cột LOB hoặc chạy **`DBCC SHRINKFILE`** di dời các trang `LOB_DATA` (`ntext`, `image`, `nvarchar(max)`, `varbinary(max)`) từ cuối file `.mdf` về đầu file:
   - Các trang LOB cũ ở cuối file chưa thể bị giải phóng ngay trên bản đồ PFS/GAM mà được đánh dấu thành **Versioned Ghost Pages**.
   - Tiến trình nền **Ghost Cleanup Task** trên Primary kiểm tra cột `low_water_mark_for_ghosts` từ tất cả các Replicas trong `sys.dm_hadr_database_replica_states`.
   - Nếu một Readable Secondary đang bận phát lại hàng đợi `redo_queue_size` (ví dụ `500 – 900 MB` log sinh ra từ chính bước di dời `4 GB` trang LOB vừa rồi!), mốc `low_water_mark_for_ghosts` của Secondary đó vẫn nằm ở LSN cũ $\rightarrow$ **Primary giữ nguyên các trang Ghost ở cuối file, làm `DBCC SHRINKFILE` chưa cắt giảm được kích thước vật lý của `.mdf` tại giây kết thúc**!
3. **Giải pháp tất định**: Ngay sau mỗi nấc di dời trang (`3 – 4 GB`), chờ `MAX(redo_queue_size)` trên mọi Replica rút xuống `< 16 MB` (để `low_water_mark_for_ghosts` tiến vượt qua LSN của bước dời trang), chờ 15 giây cho Ghost Cleanup quét sạch rồi gọi `CHECKPOINT; DBCC SHRINKFILE (File, TRUNCATEONLY);` $\rightarrow$ phần đuôi file lập tức được cắt trả về HĐH!

---

## 3. Vòng tròn VLF (`.ldf`) và Quy luật Cuộn vòng 2 Nhịp (`Two-Pass Log Backup Wrap-Around`)
```text
Trạng thái bị ghim đuôi file (alloc = 5,333 MB, đang dùng 28%, nhưng Shrink = 0 MB giảm!):
[ VLF 1..50 : Inactive (0) ] [ VLF 51..71 : Active (1) ] [ VLF 72 (Cuối file) : Active (1) <-- Con trỏ ghi hiện tại ]
                                                                                               ^ max_active_end_mb = 5,333 MB!

Bước 1 — Chạy BACKUP LOG Nhịp 1:
[ VLF 1..71 : Inactive (0) ]                             [ VLF 72 (Cuối file) : Active (1) <-- Con trỏ ghi vẫn nằm trong VLF 72 ]

Bước 2 — Có giao dịch ghi mới làm đầy nốt VLF 72 -> SQL Engine tự cuộn con trỏ ghi về VLF 1 ở đầu file,
         sau đó chạy BACKUP LOG Nhịp 2:
[ VLF 1..2 : Active (1) <-- Con trỏ mới ] [ VLF 3..72 (Toàn bộ phần đuôi 5,200 MB!) : Inactive (0) ]
                     ^ max_active_end_mb tụt về ~120 MB -> DBCC SHRINKFILE(..., 1024) cắt gọn ngay lập tức!
```
- **Quy tắc định cỡ VLF lành mạnh**: Giữ tổng số VLF của mỗi Database `< 200 – 500` VLFs bằng cách cấp phát sẵn kích thước `.ldf` hợp lý (`1 – 8 GB` tùy tải bảo trì Index) và đặt `FILEGROWTH` cố định (`256 MB` hoặc `512 MB`, tuyệt đối tránh `1 MB` hay `10%` tạo hàng nghìn VLF vụn làm chậm quá trình khởi động khôi phục DB và đồng bộ AlwaysOn).
