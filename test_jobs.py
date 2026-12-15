"""피클 작업함(jobs-app) 로컬 시험: server/probe_server.py를 띄운 뒤 돌린다.
PROBE_HOME=<폴더> PROBE_APP_KEY=appk python server/probe_server.py &
PROBE_HOME=<같은 폴더> PROBE_URL_FOR_TEST=http://localhost:8788 APP_KEY_FOR_TEST=appk python test_jobs.py"""
import base64, glob, json, os, sqlite3, sys, tempfile
HOME = os.environ["PROBE_HOME"]
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs-app"))
import app as A

SECRET = "비밀내용-절대-보내지-않음"
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 2000
for f in glob.glob(os.path.join(HOME, "inbox", "*.json")):
    os.remove(f)
json.dump({"round": "j1", "jobs": [
    {"kind": "text", "input": {"ask": "오늘의 나 한 줄"}},
    {"kind": "image", "input": {"prompt": "눈 오는 밤 고양이 둘"}},
    {"kind": "nope", "input": {}},  # 모르는 종류는 쌓지 않는다
]}, open(os.path.join(HOME, "jobplan.json"), "w"))
c = A.app.test_client()

def pending_count():  # 예약 작업 확인 스크립트가 도는 것과 같은 SQL
    con = sqlite3.connect(f"file:{A.DB_PATH}?mode=ro", uri=True)
    n = con.execute(A.CHECK_SQL, (A.now_ts() - A.LEASE_SEC,)).fetchone()[0]
    con.close()
    return n

# 1. 앱을 열면 서버의 작업 목록을 쌓는다 — 한 회차는 한 번만, 모르는 종류는 버린다
s = c.post("/api/sync").get_json()
assert s["reached"] and s["round"] == "j1" and s["added"] == 2 and s["skipped"] == ["nope"], s
assert c.post("/api/sync").get_json()["added"] == 0
assert pending_count() == 2

# 2. 화면에서 직접 쌓기 — 정해진 종류만, 입력은 짧게
assert c.post("/api/jobs", json={"kind": "text", "input": {"ask": SECRET}}).get_json()["ok"]
assert c.post("/api/jobs", json={"kind": "shell", "input": {}}).status_code == 400
assert c.post("/api/jobs", json={"kind": "text", "input": {"ask": "x" * 5000}}).status_code == 400
assert pending_count() == 3

# 3. 피클이 가져간다 — 가져간 것은 다시 안 나간다
cl = c.post("/api/jobs/claim").get_json()
assert [j["kind"] for j in cl["jobs"]] == ["text", "image", "text"] and cl["rules"], cl
assert all(j["guide"] for j in cl["jobs"])  # 종류마다 할 일은 앱 코드가 정함(입력이 아님)
assert c.post("/api/jobs/claim").get_json()["jobs"] == []
assert pending_count() == 0
text_id, image_id, secret_id = [j["id"] for j in cl["jobs"]]

# 4. 결과 돌려주기
assert c.post("/api/jobs/result", json={"id": text_id, "ok": True, "text": "회의 많은 날"}).get_json()["ok"]
img = base64.b64encode(JPEG).decode()
assert c.post("/api/jobs/result", json={"id": image_id, "ok": True, "image_b64": img}).get_json()["ok"]
assert c.get(f"/api/jobs/{image_id}/image").data == JPEG
assert c.post("/api/jobs/result", json={"id": "없음", "ok": True, "text": "a"}).status_code == 404
assert c.post("/api/jobs/result", json={"id": text_id, "ok": True, "text": "또"}).status_code == 409  # 끝난 일
big = base64.b64encode(b"\xff\xd8\xff" + b"0" * (A.MAX_IMAGE_BYTES + 1)).decode()
assert c.post("/api/jobs/result", json={"id": secret_id, "ok": True, "image_b64": big}).status_code == 413
assert c.post("/api/jobs/result", json={"id": secret_id, "ok": True,
                                        "image_b64": base64.b64encode(b"PNG...").decode()}).status_code == 400
assert c.post("/api/jobs/result", json={"id": secret_id, "ok": False, "error": "할 수 없는 일"}).get_json()["ok"]

jobs = {j["id"]: j for j in c.get("/api/load").get_json()["jobs"]}
assert jobs[text_id]["status"] == "done" and jobs[text_id]["result_text"] == "회의 많은 날"
assert jobs[image_id]["status"] == "done" and jobs[image_id]["has_image"]
assert jobs[secret_id]["status"] == "failed" and jobs[secret_id]["error"] == "할 수 없는 일"

# 5. 가져가고 답이 없으면 빌림 시간 뒤 다시 나가고, 세 번째에도 안 되면 실패로 닫는다
jid = c.post("/api/jobs", json={"kind": "text", "input": {"ask": "다시"}}).get_json()["job"]["id"]
for attempt in range(1, A.MAX_ATTEMPTS + 1):
    got = c.post("/api/jobs/claim").get_json()["jobs"]
    assert [j["id"] for j in got] == [jid], (attempt, got)
    A.now_ts = (lambda base, k: (lambda: base + k * (A.LEASE_SEC + 1)))(A.time.time(), attempt)
c.post("/api/jobs/claim")
assert {j["id"]: j for j in c.get("/api/load").get_json()["jobs"]}[jid]["status"] == "failed"
assert pending_count() == 0

# 6. 시험 서버엔 때 · 종류 · 크기만 간다 — 입력 · 결과 내용은 안 간다
evs = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(HOME, "inbox", "*.json")))]
kinds = [e["kind"] for e in evs]
assert "sync" in kinds and "claim" in kinds and "result" in kinds, kinds
dump = json.dumps(evs, ensure_ascii=False)
assert SECRET not in dump and "회의 많은 날" not in dump and "고양이" not in dump, dump
r = [e for e in evs if e["kind"] == "result" and e.get("image_bytes")]
assert r and r[0]["image_bytes"] == len(JPEG) and r[0]["job_kind"] == "image", r

# 7. 서버에 못 닿으면 조용히 건너뛴다
A.PROBE_URL_FOR_TEST = "http://localhost:1"
s = c.post("/api/sync").get_json()
assert s["reached"] is False and s["added"] == 0, s
print("all ok")
