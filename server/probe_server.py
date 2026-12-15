"""피클 시험대 결과 서버 — 이 맥에서 도는 판(파이썬 표준 라이브러리만). worker/worker.js와 같은 길.

- GET  /plan     (X-Probe-Key: 앱 열쇠) → PROBE_HOME/plan.json
- GET  /jobplan  (X-Probe-Key: 앱 열쇠) → PROBE_HOME/jobplan.json (피클 작업함이 쌓을 작업)
- POST /ingest   (X-Probe-Key: 앱 열쇠) → PROBE_HOME/inbox/<시각>-<임의>.json (64KB까지, JSON만)
열쇠가 틀리면 404. 결과 읽기 · 시험 목록 바꾸기는 이 맥에서 파일로 한다(바깥 길 없음).
"""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.environ["PROBE_HOME"]
KEY = os.environ["PROBE_APP_KEY"]
PORT = int(os.environ.get("PROBE_PORT", "8788"))
MAX_BODY = 64 * 1024
KST = timezone(timedelta(hours=9))


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _ok_key(self):
        if self.headers.get("X-Probe-Key") != KEY:
            self._send(404, {"error": "not_found"})
            return False
        return True

    def do_GET(self):
        if self.path == "/health":  # 터널 확인용, 열쇠 없이 되지만 아무것도 안 알려 줌
            return self._send(200, {"ok": True})
        if not self._ok_key():
            return
        if self.path in ("/plan", "/jobplan"):  # /jobplan은 피클 작업함(jobs-app)이 쌓을 작업 목록
            name, empty = ("plan.json", {"round": "none", "tests": []}) if self.path == "/plan" \
                else ("jobplan.json", {"round": "none", "jobs": []})
            try:
                with open(os.path.join(HOME, name)) as f:
                    return self._send(200, json.load(f))
            except FileNotFoundError:
                return self._send(200, empty)
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if not self._ok_key():
            return
        if self.path != "/ingest":
            return self._send(404, {"error": "not_found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._send(413, {"error": "too_big"})
        raw = self.rfile.read(n)
        try:
            json.loads(raw)
        except ValueError:
            return self._send(400, {"error": "not_json"})
        os.makedirs(os.path.join(HOME, "inbox"), exist_ok=True)
        name = datetime.now(KST).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3) + ".json"
        with open(os.path.join(HOME, "inbox", name), "wb") as f:
            f.write(raw)
        self._send(200, {"ok": True, "id": name})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
