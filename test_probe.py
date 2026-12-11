"""로컬 시험: 결과 서버(wrangler dev, :8799)를 띄운 뒤 돌린다.
PROBE_URL_FOR_TEST=http://localhost:8799 APP_KEY_FOR_TEST=appk python test_probe.py"""
import json, os, sys, tempfile, urllib.request
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "mini-app"))
import app as A

c = A.app.test_client()
p = c.get("/api/plan").get_json()
assert p["reached"] and p["round"] == "r1" and not p["done"], p
w = c.get("/api/whoami", headers={"X-User": "someone@example.com", "X-User-Role": "owner"}).get_json()
assert w["has_user"] and w["role"] == "owner" and len(w["user_hash8"]) == 8 and "someone" not in json.dumps(w), w
assert c.get("/api/whoami").get_json()["has_user"] is False
assert c.get("/api/slow?sec=1").get_json()["slept"] >= 1
assert c.post("/api/reqsize", data=b"x" * 150 * 1024).get_json()["bytes"] == 150 * 1024
assert len(c.get("/api/respsize?kb=200").data) == 200 * 1024
assert len(c.get("/api/respsize?kb=99999").data) == A.MAX_KB * 1024
r = c.post("/api/report", json={"round": "r1", "results": [{"type": "slow", "sec": 1, "status": 200, "ms": 1003}]},
           headers={"X-User": "someone@example.com", "X-User-Role": "member"}).get_json()
assert r["sent"], r
assert c.get("/api/plan").get_json()["done"] is True
req = urllib.request.Request(A.PROBE_URL + "/events", headers={"X-Probe-Key": "admk"})
ev = json.loads(urllib.request.urlopen(req).read())["events"][-1]["body"]
assert ev["round"] == "r1" and ev["who"]["role"] == "member" and "someone" not in json.dumps(ev), ev
# 앱 열쇠로는 결과를 못 읽음
try:
    urllib.request.urlopen(urllib.request.Request(A.PROBE_URL + "/events", headers={"X-Probe-Key": "appk"})); raise SystemExit("app key read events")
except urllib.error.HTTPError as e:
    assert e.code == 404
# 서버에 못 닿을 때
A.PROBE_URL = "http://localhost:1"
p = c.get("/api/plan").get_json()
assert p["reached"] is False and p["tests"] == [], p
assert c.post("/api/report", json={"round": "r2", "results": []}).get_json()["sent"] is False
print("all ok")
