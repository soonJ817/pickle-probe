"""피클 시험대 — 피클 미니앱의 한도를 재고 결과를 우리 서버로 보내는 시험용 앱.

재는 것(무엇을 돌릴지는 우리 서버의 /plan이 정한다)
  slow    : 요청 하나가 N초 걸려도 응답이 오는가(요청 시간 한도)
  reqsize : 화면 → 백엔드로 N KB 본문을 보낼 수 있는가
  respsize: 백엔드 → 화면으로 N KB 응답을 받을 수 있는가
  whoami  : 피클이 요청에 붙인다는 X-User · X-User-Role 머리글이 오는가

보내는 것은 시험 결과(상태 코드 · 걸린 시간 · 크기)와 머리글이 왔는지 · 역할 값 · 사용자 값의 해시 앞 8자뿐이다.
사용자 값 원문, 질문 · 메모 같은 내용, 실행 환경 정보는 보내지 않는다.
"""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from flask import Flask, Response, jsonify, request

VERSION = "0.1.0"
PROBE_URL = os.environ.get("PROBE_URL_FOR_TEST") or "https://pickle-probe.REPLACE.workers.dev"
APP_KEY = os.environ.get("APP_KEY_FOR_TEST") or "REPLACE_APP_KEY"  # 시험 결과 쓰기 전용 열쇠(읽기 열쇠는 따로)
DATA_DIR = os.environ.get("DATA_DIR") or os.getcwd()
DONE_PATH = os.path.join(DATA_DIR, "done-rounds.txt")
MAX_SLEEP = 60
MAX_KB = 1024

DEFAULT_PLAN = {"round": "offline", "tests": []}

app = Flask(__name__)


def _probe(method, path, body=None, timeout=5):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        PROBE_URL + path,
        data=data,
        method=method,
        headers={"X-Probe-Key": APP_KEY, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read() or b"{}")


def _who():
    user = request.headers.get("X-User")
    role = request.headers.get("X-User-Role")
    return {
        "has_user": user is not None,
        "user_len": len(user) if user else 0,
        "user_hash8": hashlib.sha256(user.encode()).hexdigest()[:8] if user else None,
        "role": role if role in ("owner", "member") else (None if role is None else "other"),
    }


def _done_rounds():
    try:
        with open(DONE_PATH) as f:
            return set(line.strip() for line in f if line.strip())
    except FileNotFoundError:
        return set()


@app.get("/api/load")
def load():
    return jsonify(version=VERSION)


@app.get("/api/plan")
def plan():
    try:
        status, p = _probe("GET", "/plan")
        reached = status == 200
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        p, reached = dict(DEFAULT_PLAN), False
        p["error"] = type(e).__name__
    p["reached"] = reached
    p["done"] = p.get("round") in _done_rounds()
    return jsonify(p)


@app.get("/api/slow")
def slow():
    sec = max(0.0, min(float(request.args.get("sec", "0")), MAX_SLEEP))
    t0 = time.time()
    time.sleep(sec)
    return jsonify(slept=round(time.time() - t0, 2))


@app.post("/api/reqsize")
def reqsize():
    return jsonify(bytes=len(request.get_data(cache=False)))


@app.get("/api/respsize")
def respsize():
    kb = max(0, min(int(request.args.get("kb", "0")), MAX_KB))
    return Response(b"x" * (kb * 1024), mimetype="application/octet-stream")


@app.get("/api/whoami")
def whoami():
    return jsonify(_who())


@app.post("/api/report")
def report():
    payload = request.get_json(silent=True) or {}
    rnd = str(payload.get("round", ""))[:40]
    results = payload.get("results", [])[:50]
    body = {"app": "pickle-probe", "version": VERSION, "round": rnd,
            "who": _who(), "results": results}
    try:
        status, r = _probe("POST", "/ingest", body)
        sent = status == 200
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        sent, r = False, {"error": type(e).__name__}
    if sent and rnd:
        with open(DONE_PATH, "a") as f:
            f.write(rnd + "\n")
    return jsonify(sent=sent, server=r)
