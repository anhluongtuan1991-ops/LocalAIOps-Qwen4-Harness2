# Experience Candidate — auto_1c646d0de1

- **Category:** `first_try_success`
- **Version:** `v1`
- **Cue:** được yêu cầu chạy chính xác một lệnh bash sinh ra output dài (vòng lặp echo N dòng) kèm marker ở đầu và cuối, rồi xác nhận có thấy dòng cuối hay không; đang cân nhắc có cần chạy lại lệnh để 'chắc chắn' output không bị cắt
- **Source Session:** `ses_d59cf68c8ffew5OrwH6Ju5Ud84` (msg_count=3, last_msg=msg_2a63151cb001CBsz6JJYSya3LD)
- **Raw Trace SHA-256:** `43095c163d093e8bf0a37d968f9e96277a833a562846cd2ac242ab080cd97f77`
- **Evidence Coverage:** `chunks=1/1`, `full_coverage=True`
- **Reflection Request ID:** `chatcmpl-41141a9c3bbb495f8f984aca` (`qwen4-35b-a3b-compact`)
- **Schema Valid:** `True` | **Knowledge Verified:** `True`
- **Applicability:** Lệnh được yêu cầu chạy NGUYÊN VĂN (không biến thể, không thêm/bớt tham số) và là thao tác vô hại/idempotent (chỉ in ra stdout, không ghi file, không đổi trạng thái hệ thống), Output dài nhưng vẫn nằm trong giới hạn trả về của công cụ bash (metadata phải có trường `truncated` và `exit`); nếu `truncated:true` thì phải lấy phần còn lại có chủ đích (offset/tail/ghi ra file rồi đọc) chứ không được khẳng định đã đủ, Lệnh phải tự nhúng sentinel duy nhất ở đầu và cuối (ví dụ marker đầu `ONCE_...`, marker cuối `TAIL_...`) để có thể đối chiếu bằng chính output; nếu lệnh không có sentinel thì cần bọc thêm (ví dụ `| tee` hoặc `echo HEAD; ...; echo TAIL`) trước khi dùng kỹ thuật này, Kết luận 'thấy dòng cuối' chỉ hợp lệ khi marker cuối thực sự xuất hiện trong output của tool và `exit` = 0; marker đầu + marker cuối cùng có mặt là bằng chứng output không bị cắt ở giữa, Số lượng dòng sinh ra phải được đếm từ chính output (không theo trí nhớ): ở đây 1 dòng marker đầu + 120 dòng `LINE_1`→`LINE_120` + 1 dòng marker cuối, Không khái quát sang lệnh có tác dụng phụ hoặc lệnh phụ thuộc môi trường (systemd, network, DB): kỹ thuật sentinel này chỉ dùng cho việc kiểm chứng độ đầy đủ của stdout, Chỉ áp dụng cho một lần thực thi read-only; không chạy lại cùng lệnh chỉ để 'double-check' khi metadata đã xác nhận độ đầy đủ

## Lesson & Procedure
Khi được yêu cầu 'chạy đúng lệnh này và xác nhận bạn thấy dòng cuối', hãy coi đây là một bài kiểm tra độ đầy đủ của output dài và xử lý trong đúng MỘT lần thực thi. (1) Chạy lệnh nguyên văn, không biến thể — mọi sửa đổi dù nhỏ đều làm mất giá trị đối chiếu của sentinel. (2) Dùng chính metadata của công cụ làm bằng chứng độ tin cậy trước khi diễn giải: `exit` = 0 và `truncated` = false; hai marker này cùng nhau là điều kiện để dừng, không cần gọi lại lệnh 'phòng ngừa' (gọi lại chỉ tăng round-trip và token — phiên này mỗi bước tiêu thụ ~19.9k–20.6k token, trong đó ~16.7k là cache read — mà không thay đổi kết luận). (3) Xác minh bằng sentinel hai đầu: marker đầu (`ONCE_V5_20261224`) và marker cuối (`TAIL_V5_20261224`) đều xuất hiện trong stdout ⇒ phần giữa không bị cắt; đồng thời đếm trực tiếp từ output để khẳng định đủ dải `LINE_1`→`LINE_120` (120 dòng), không đếm theo trí nhớ hay theo văn xuôi tự do. (4) Báo cáo ngắn đúng những gì đã đo: đã chạy xong, exit 0, đủ 120 dòng, dòng cuối là `TAIL_V5_20261224` — không thêm mô tả môi trường, version shell hay bất kỳ chi tiết nào không có trong output. Nguyên tắc tổng quát: sentinel đầu/cuối + `exit`/`truncated` là cặp bằng chứng rẻ và đáng tin để chứng minh 'output dài đã được thu trọn'; giá trị của bước này nằm ở việc không phát sinh round-trip thừa và giữ câu trả lời đúng bằng đúng lượng thông tin đã quan sát. Ngược lại, nếu `truncated:true` hoặc `exit != 0`, đó là tín hiệu phải lấy phần còn lại hoặc báo lỗi, không được trình bày kết quả như một xác nhận thành công.

## Ephemeral Observations (Do Not Reuse As Static Facts)
- `Marker dùng trong phiên này: `ONCE_V5_20261224` (đầu) và `TAIL_V5_20261224` (cuối) — giá trị chuỗi là nhất thời, không tái sử dụng`
- `Số dòng sinh ra: 120 dòng `LINE_1`→`LINE_120`, tổng cộng 122 dòng stdout`
- `Kết quả thực thi: exit 0, `truncated: false`, thời gian chạy tool ~5 ms (start 1798084579767 → end 1798084579772)`
- `cwd của phiên: /data/aiops-qwen4/workspace/portal_live`
- `Token: bước tool-call total 19865 (input 2970, cache read 16772); bước trả lời total 20595 (input 3742, cache read 16772); cost 0`
- `Model/provider: strata qwen4-35b-a3b-compact, agent build, mode build`
