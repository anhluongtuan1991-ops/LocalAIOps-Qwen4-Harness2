# Tài liệu đọc sâu — haproxy-load-balancing-and-timers

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/haproxy-load-balancing-and-timers/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới.

## Chi tiết thực hành
- Dựa đúng custom log-format và mode. %tsc gồm termination state và cookie flags; đối chiếu phiên bản với HAProxy docs, mã sQ/sH/SH/PH/SC là dấu hiệu không phải RCA. %TR, Tw, Tc, Tr, Ta có ngữ nghĩa và giá trị -1 theo pha; dùng đúng timer cho độ trễ phân vị.
- `curl -sS 'http://<authorized-host>:<port>/stats;csv;norefresh'` giữ URL trong dấu nháy; parse theo header CSV, không dựa vị trí cột cố định. Stats socket đọc show info/stat/errors theo quyền; counters có thể reset/reload, kiểm tra uptime và epoch.
- HTTP/1.1 chunked: đối chiếu response headers và byte/chunk framing trên GET đại diện; lỗi Content-Length kèm Transfer-Encoding hoặc thiếu terminal chunk cần xác minh protocol và hop phát. Không dùng probe trên đường dẫn nhạy cảm/có side effect.
- Health check: đối chiếu mục tiêu check với hành vi ứng dụng, status matcher, timeout connect/check, inter, fall/rise và tải; kiểm tra node trả lỗi thật hay false flap.
- Khi thay cấu hình đã được duyệt, kiểm tra `haproxy -c -f <config>`, impact, health và thời gian tải; so sánh queue, retry, traffic và lỗi sau/sự kiện cao điểm. Timeout 60/300 giây trong hồ sơ batch chỉ là case.

Nguồn kinh nghiệm: EXP-INFRA-02, EXP-INFRA-05, EXP-INFRA-09, EXP-INFRA-14.

## Lệnh đọc log: phân biệt pha kết nối/chờ

Mẫu cho HTTP log mặc định có cụm `[accept_date] frontend backend/server TR/Tw/Tc/Tr/Ta status bytes req_cookie res_cookie %tsc ...`; syslog prefix có thể khác, tuyệt đối kiểm tra log-format/version. Nếu dùng custom/TCP log, chọn mapping đúng, không áp parser này. Lấy file/window đã được phép đọc (ví dụ bản trích log trong workspace; không glob toàn bộ log). Python đọc stdin, không sửa file, xuất thống kê theo nhóm termination sQ/sH/SH/PH/SC (case-sensitive), bỏ -1 theo từng timer và không tính +Ta/logasap vào avg Ta. n là số mẫu có hiệu lực, không coi missing = 0; bỏ qua các dòng không khớp được đếm riêng, không gọi mean là p99.

```bash
python3 -c '
import sys
from collections import Counter, defaultdict

wanted = {"sQ", "sH", "SH", "PH", "SC"}
counts, partial = Counter(), Counter()
sums, samples = defaultdict(Counter), defaultdict(Counter)
bad = 0
for line in sys.stdin:
    fields = line.split()
    try:
        i = next(j for j, v in enumerate(fields)
                 if v.startswith("[") and v.endswith("]") and "/" in v and ":" in v)
        raw = fields[i + 3].split("/")
        state = fields[i + 8][:2]
        if len(raw) != 5 or len(fields[i + 8]) != 4:
            raise ValueError("unexpected log format")
        vals = [int(x) for x in raw]
        if any(x < -1 for x in vals):
            raise ValueError("invalid timer")
    except (ValueError, IndexError, StopIteration):
        bad += 1
        continue
    if state not in wanted:
        continue
    counts[state] += 1
    if raw[4].startswith("+"):
        partial[state] += 1
    for name, value in zip(("TR", "Tw", "Tc", "Tr", "Ta"), vals):
        if value == -1 or (name == "Ta" and raw[4].startswith("+")):
            continue
        sums[state][name] += value
        samples[state][name] += 1
for state in sorted(wanted):
    print(state, "rows", counts[state], "partial_Ta", partial[state],
          {n: {"n": samples[state][n], "avg_ms": round(sums[state][n]/samples[state][n], 2)}
           for n in ("Tw", "Tc", "Tr", "Ta") if samples[state][n]})
print("unparsed_lines", bad)
' < haproxy_http_sample.log
```

Diễn giải: sQ timeout ở queue, sH timeout chờ response headers, SH server abort trong pha header, PH proxy từ chối/gián đoạn ở pha header (xem log lỗi và phiên bản), SC server-side abort/refused trong pha connect. Mã chỉ định vị pha; đối chiếu Tw/Tc/Tr, status, queue, retry, server health và thời gian. Nếu format cũ có Tq/Tt thay TR/Ta, đổi mapping theo tài liệu.

## Maxconn và timeout tunnel
- Global maxconn giới hạn kết nối đồng thời process-wide; frontend maxconn giới hạn listener/frontend, có thể gây backlog **trước khi HAProxy accept** (không nhất thiết hiện Tw). So sánh CurrConns/Maxconn, frontend scur/slim, kernel listen backlog và FD. Server maxconn / default-server maxconn trong backend giới hạn slot vào từng server (theo version/mode có thể là concurrent requests), làm backend/server queue và Tw tăng dù backend CPU thấp. Backend không có một directive maxconn độc lập phổ quát; phân biệt queue backend, server, maxqueue, fullconn và health.
- sQ + Tw sát timeout queue + qcur/qmax, scur/slim phù hợp = giả thuyết slot queue; cần log/config/stats cùng epoch. Không tăng maxconn/timeout mù vì có thể chuyển nghẽn sang DB/thread pool; đánh giá capacity rồi đề xuất nếu được yêu cầu.
- timeout tunnel là inactivity hai phía khi tunnel được thiết lập (WebSocket upgrade, TCP tunnel/HTTP CONNECT theo mode), có thể thay timeout client/server trong trạng thái tunnel. SSE/gRPC streaming thông thường chưa chắc là tunnel; kiểm tra timeout client/server, HTTP/2 stream/idle, heartbeat/keepalive, middlebox và trạng thái đóng trước khi quy về timeout tunnel. Không tăng vô hạn hoặc sửa runtime socket khi chưa được Owner duyệt.

Nguồn: https://docs.haproxy.org/3.2/configuration.html ; https://www.haproxy.com/documentation/haproxy-configuration-tutorials/performance/overload-protection/

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
