import base64
import json
import os
import socket
import ssl
import struct
import subprocess
import time
import urllib.request
from datetime import datetime, timezone, timedelta

TZ_VN = timezone(timedelta(hours=7))
OUT_ROOT = r"e:\Balance\output\independent_eval_v5_20261227"
EV_DIR = os.path.join(OUT_ROOT, "evidence")
os.makedirs(EV_DIR, exist_ok=True)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = "https://<AIOPS_PORTAL_HOST>:8443"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


class MiniCDP:
    def __init__(self, ws_url: str):
        rest = ws_url.split("ws://", 1)[1]
        host_port, path = rest.split("/", 1)
        host, port = host_port.split(":")
        path = "/" + path
        self.sock = socket.create_connection((host, int(port)), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host_port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        self._buf = buf.split(b"\r\n\r\n", 1)[1]
        self._id = 0
        self.events = []

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("WS closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _recv_frame(self) -> str:
        while True:
            hdr = self._recv_exact(2)
            opcode = hdr[0] & 0x0F
            masked = (hdr[1] & 0x80) != 0
            length = hdr[1] & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else b""
            payload = self._recv_exact(length)
            if masked:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 0x8:
                raise EOFError("WS close frame")
            if opcode == 0x9:
                self._send_frame(payload, opcode=0xA)
                continue
            if opcode in (0x1, 0x2):
                return payload.decode("utf-8", "replace")

    def _send_frame(self, data: bytes, opcode: int = 0x1):
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + mask + masked)

    def call(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        cid = self._id
        msg = json.dumps({"id": cid, "method": method, "params": params or {}})
        self._send_frame(msg.encode("utf-8"))
        while True:
            raw = self._recv_frame()
            obj = json.loads(raw)
            if "method" in obj:
                self.events.append(obj)
                continue
            if obj.get("id") == cid:
                if "error" in obj:
                    raise RuntimeError(str(obj["error"]))
                return obj.get("result") or {}

    def eval_js(self, expr: str):
        res = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return (res.get("result") or {}).get("value")

    def screenshot(self, filename: str):
        res = self.call("Page.captureScreenshot", {"format": "png"})
        out = os.path.join(EV_DIR, filename)
        with open(out, "wb") as f:
            f.write(base64.b64decode(res["data"]))
        return out

    def close(self):
        self.sock.close()


def get_json(path: str):
    req = urllib.request.Request(
        BASE + path,
        headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    user_dir = os.path.join(OUT_ROOT, "_chrome_tmp_profile")
    os.makedirs(user_dir, exist_ok=True)
    proc = subprocess.Popen(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--ignore-certificate-errors",
            "--window-size=1650,1080",
            "--remote-debugging-port=19231",
            f"--user-data-dir={user_dir}",
            f"{BASE}/inventory",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    ui_snap = {"captured_at": datetime.now(TZ_VN).isoformat(), "pages": {}, "xhr_urls": []}
    try:
        ws_url = None
        for _ in range(30):
            try:
                tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:19231/json", timeout=3).read().decode())
                pages = [t for t in tabs if t.get("type") == "page"]
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if not ws_url:
            raise RuntimeError("Could not connect to headless Chrome CDP")

        cdp = MiniCDP(ws_url)
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Network.enable")
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 1650, "height": 1080, "deviceScaleFactor": 1, "mobile": False})

        routes = [
            ("inventory", "/inventory", "UI_V5_PRETEST_01_Inventory.png"),
            ("ppc", "/ppc", "UI_V5_PRETEST_02_PPC.png"),
            ("monitor", "/monitor", "UI_V5_PRETEST_03_Monitor.png"),
            ("files", "/files", "UI_V5_PRETEST_04_Files.png"),
            ("chat", "/chat", "UI_V5_PRETEST_05_Chat.png"),
        ]
        for key, route, shot in routes:
            cdp.call("Page.navigate", {"url": f"{BASE}{route}"})
            time.sleep(4.0)
            txt = cdp.eval_js("document.body ? document.body.innerText.slice(0, 6000) : ''")
            btns = cdp.eval_js("[...document.querySelectorAll('button')].map(b => (b.innerText||'').trim()).filter(Boolean).slice(0, 60)")
            cdp.screenshot(shot)
            ui_snap["pages"][key] = {"route": route, "screenshot": shot, "buttons": btns, "visible_text": txt}

        xhr_urls = sorted(
            {
                ev.get("params", {}).get("request", {}).get("url", "")
                for ev in cdp.events
                if ev.get("method") == "Network.requestWillBeSent"
                and "/api/" in ev.get("params", {}).get("request", {}).get("url", "")
            }
        )
        ui_snap["xhr_urls"] = xhr_urls
        cdp.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    # Check V3 13 historical timeout session IDs read-only
    v3_timeout_ids = [
        ("V3_T01_Domain_Knowledge", "ses_d53e7b650ffe6MkmbUnqSqAczp"),
        ("V3_T02_Infra_Awareness_HinnoDev", "ses_d53d45b55ffeKW4mNhxx6b6DNs"),
        ("V3_T03_Live_Infra_Investigation", "ses_d53c59acfffeuOvsEqGTI9I7Bj"),
        ("V3_T06_Technical_Research", "ses_d53bc0a1bffeI8TYOfffBC5QN5"),
        ("V3_T09_P3_S1_Postgres", "ses_d539c6d94ffe5KSa2ZUsWqgATh"),
        ("V3_T09_P3_S2_InfraLab", "ses_d539c6d86ffe7u845kFB7GNPQU"),
        ("V3_T09_P3_S3_SqlServer", "ses_d539c6d75ffeorN5FfEO8NiDBl"),
        ("V3_K01_SelfCorrection_Seed", "ses_d5393dd0fffem1Lz6SXnmOBVWk"),
        ("V3_FTS_FirstTrySuccess_Seed", "ses_d53908078ffe9OV0PcNFhwwM0t"),
        ("V3_K10_InvalidKnowledge_Seed", "ses_d538bd754ffeKSzRsQf0q2IPb5"),
        ("V3_K03_CrossSession_Retrieval", "ses_d5367362affeJFvIZg4s9U0krk"),
        ("V3_K05_Generalization", "ses_d53581775ffeHxKDgDtaVZ76jV"),
        ("V3_K08_Freshness_StaleOverride", "ses_d5342b975ffexChP9YpZUcKU7x"),
    ]
    lstat = get_json("/api/learning/status")
    cands_resp = get_json("/api/learning/candidates")
    cands = cands_resp.get("candidates", cands_resp if isinstance(cands_resp, list) else [])
    sessions_resp = get_json("/api/opencode/session?directory=%2Fdata%2Faiops-qwen4%2Fworkspace%2Fportal_live")
    ses_map = {s.get("id"): s for s in (sessions_resp if isinstance(sessions_resp, list) else [])}

    v3_audit = []
    for label, sid in v3_timeout_ids:
        matched_cands = [c for c in cands if c.get("source_session_id") == sid or sid in json.dumps(c)]
        in_ses_list = sid in ses_map
        err = (lstat.get("per_session_errors") or {}).get(sid)
        v3_audit.append({
            "label": label,
            "session_id": sid,
            "in_portal_live_session_list": in_ses_list,
            "candidate_count": len(matched_cands),
            "candidate_states": [c.get("lifecycle_state") or c.get("status") for c in matched_cands],
            "per_session_error": err,
        })

    ui_snap["v3_13_historical_timeout_audit"] = v3_audit
    ui_snap["learning_status_now"] = lstat

    out_path = os.path.join(EV_DIR, "UI_V5_PRETEST_DOM_AND_AL0_SNAPSHOT.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(ui_snap, f, indent=2, ensure_ascii=False)

    print("SAVED ->", out_path)
    print("XHR URLS:", json.dumps(xhr_urls, indent=2))
    for k, v in ui_snap["pages"].items():
        print(f"\n=== PAGE: {k} ===")
        print(v["visible_text"][:1600])
    print("\n=== V3 13 TIMEOUT SESSIONS ===")
    print(json.dumps(v3_audit, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
