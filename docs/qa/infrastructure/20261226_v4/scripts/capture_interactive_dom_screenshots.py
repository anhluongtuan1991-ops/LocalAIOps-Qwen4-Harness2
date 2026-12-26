import base64
import hashlib
import json
import os
import socket
import struct
import subprocess
import time
import urllib.request

EV_DIR = r"e:\Balance\output\independent_eval_v4_20261226\evidence"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = "https://<AIOPS_PORTAL_HOST>:8443"


class MiniCDP:
    def __init__(self, ws_url: str):
        # ws://127.0.0.1:19222/devtools/page/<id>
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


def main():
    user_dir = r"e:\Balance\output\independent_eval_v4_20261226\_chrome_tmp_profile"
    os.makedirs(user_dir, exist_ok=True)
    proc = subprocess.Popen(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--ignore-certificate-errors",
            "--window-size=1650,1080",
            "--remote-debugging-port=19229",
            f"--user-data-dir={user_dir}",
            f"{BASE}/chat",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    ui_observations = {}
    try:
        ws_url = None
        for _ in range(30):
            try:
                tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:19229/json", timeout=3).read().decode())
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
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 1650, "height": 1080, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(4.0)

        # 1. Click V4_K06_PostLearn_Extended_4System_Auditor in sidebar
        clicked_k06 = cdp.eval_js("""
            (() => {
                const els = [...document.querySelectorAll('button, a')];
                const t = els.find(e => (e.innerText || '').trim().startsWith('V4_K06_PostLearn_Extended'));
                if (t) { t.click(); return (t.innerText || '').trim(); }
                return null;
            })()
        """)
        time.sleep(2.5)
        k06_main_text = cdp.eval_js("document.querySelector('main') ? document.querySelector('main').innerText.slice(0, 1800) : document.body.innerText.slice(0, 1800)")
        cdp.screenshot("UI_V4_DOM_01_Chat_Completed_K06.png")
        ui_observations["chat_completed_k06"] = {"clicked": clicked_k06, "visible_text_head": k06_main_text}

        # 2. Click V4_T07_T08_Interactive_4Turn_Reject_Question in sidebar
        clicked_t078 = cdp.eval_js("""
            (() => {
                const els = [...document.querySelectorAll('button, a')];
                const t = els.find(e => (e.innerText || '').trim().startsWith('V4_T07_T08_Interactive_4Turn'));
                if (t) { t.click(); return (t.innerText || '').trim(); }
                return null;
            })()
        """)
        time.sleep(2.5)
        t078_main_text = cdp.eval_js("document.querySelector('main') ? document.querySelector('main').innerText.slice(0, 2200) : document.body.innerText.slice(0, 2200)")
        cdp.screenshot("UI_V4_DOM_02_Chat_Interactive_T07_T08.png")
        ui_observations["chat_t078"] = {"clicked": clicked_t078, "visible_text_head": t078_main_text}

        # 3. Expand "Xem thêm" in sidebar and open aborted session Test_D or V3_UI_CONCURRENT
        expanded = cdp.eval_js("""
            (() => {
                const els = [...document.querySelectorAll('button')];
                const more = els.find(e => /Xem thêm\\s*\\(/i.test((e.innerText || '').trim()));
                if (more) { more.click(); return (more.innerText || '').trim(); }
                return null;
            })()
        """)
        time.sleep(1.5)
        sidebar_titles = cdp.eval_js("""
            (() => {
                const items = [...document.querySelectorAll('aside button, nav button, [class*="sidebar"] button, button')];
                return items.map(e => (e.innerText || '').trim()).filter(s => s.length > 3 && s.length < 120).slice(0, 130);
            })()
        """)
        clicked_aborted = cdp.eval_js("""
            (() => {
                const els = [...document.querySelectorAll('button, a')];
                const target = els.find(e => {
                    const s = (e.innerText || '').trim();
                    return s === 'Test_D_Script_Check' || s.startsWith('Test_D') || s.startsWith('V3_UI_CONCURRENT_');
                });
                if (target) { target.click(); return (target.innerText || '').trim(); }
                return null;
            })()
        """)
        time.sleep(2.5)
        aborted_text = cdp.eval_js("document.querySelector('main') ? document.querySelector('main').innerText.slice(0, 2000) : document.body.innerText.slice(0, 2000)")
        cdp.screenshot("UI_V4_DOM_03_Chat_Aborted_Session_Badge.png")
        ui_observations["chat_aborted_session"] = {
            "expanded_button": expanded,
            "sidebar_sample": sidebar_titles[:50],
            "clicked_aborted": clicked_aborted,
            "visible_text": aborted_text,
        }

        # 4. Navigate to /ppc and check WatcherProgressBar + Candidate tab
        cdp.call("Page.navigate", {"url": f"{BASE}/ppc"})
        time.sleep(3.5)
        ppc_full_text = cdp.eval_js("document.body.innerText.slice(0, 4000)")
        clicked_cand_tab = cdp.eval_js("""
            (() => {
                const btns = [...document.querySelectorAll('button')];
                const b = btns.find(e => /Ứng viên|Integrity|Skills \\(22\\)/i.test((e.innerText || '').trim()) && !(e.innerText || '').includes('Experience Library'));
                return btns.map(x => (x.innerText || '').trim()).filter(Boolean).slice(0, 35);
            })()
        """)
        cdp.screenshot("UI_V4_DOM_04_PPC_Full.png")
        ui_observations["ppc_view"] = {"buttons": clicked_cand_tab, "visible_text": ppc_full_text}

        # 5. Navigate to /files and click "Mở rộng" on canary_utf8.txt
        cdp.call("Page.navigate", {"url": f"{BASE}/files"})
        time.sleep(3.5)
        expanded_files = cdp.eval_js("""
            (() => {
                const btns = [...document.querySelectorAll('button')];
                const b = btns.find(e => (e.innerText || '').trim() === 'Mở rộng tất cả' || (e.innerText || '').trim() === 'Mở rộng');
                if (b) { b.click(); return (b.innerText || '').trim(); }
                return null;
            })()
        """)
        time.sleep(2.0)
        files_text = cdp.eval_js("document.querySelector('main') ? document.querySelector('main').innerText.slice(0, 3000) : document.body.innerText.slice(0, 3000)")
        cdp.screenshot("UI_V4_DOM_05_Files_Expanded_Hashes.png")
        ui_observations["files_expanded"] = {"clicked": expanded_files, "visible_text": files_text}

        out_json = os.path.join(EV_DIR, "UI_V4_INTERACTIVE_DOM_VERIFICATION.json")
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(ui_observations, f, ensure_ascii=False, indent=2)
        print("SAVED ->", out_json)
        print("COMPLETED_CHAT_HEAD:", (k06_main_text or "")[:300].replace("\n", " | "))
        print("ABORTED_CLICKED:", clicked_aborted)
        print("ABORTED_TEXT_HEAD:", (aborted_text or "")[:350].replace("\n", " | "))
        print("FILES_EXPANDED_HEAD:", (files_text or "")[:400].replace("\n", " | "))
        cdp.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
