// 피클 미니앱 시험 결과를 받는 고정 주소 서버.
// - GET  /plan            (X-Probe-Key: APP_KEY)   다음에 돌릴 시험 목록
// - POST /ingest          (X-Probe-Key: APP_KEY)   시험 결과 저장(본문 64KB까지)
// - GET  /events?since=   (X-Probe-Key: ADMIN_KEY) 받은 결과 읽기(맥에서)
// - PUT  /plan            (X-Probe-Key: ADMIN_KEY) 시험 목록 바꾸기(맥에서)
// 열쇠가 틀리면 404로 숨긴다.
const MAX_BODY = 64 * 1024;
const json = (o, s = 200) =>
  new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json" } });

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const key = req.headers.get("x-probe-key") || "";
    const isApp = env.APP_KEY && key === env.APP_KEY;
    const isAdmin = env.ADMIN_KEY && key === env.ADMIN_KEY;
    if (!isApp && !isAdmin) return new Response("not found", { status: 404 });

    if (url.pathname === "/plan" && req.method === "GET") {
      const plan = await env.PROBE.get("plan");
      return json(plan ? JSON.parse(plan) : { round: "none", tests: [] });
    }
    if (url.pathname === "/ingest" && req.method === "POST") {
      const body = await req.text();
      if (body.length > MAX_BODY) return json({ error: "too_big" }, 413);
      try { JSON.parse(body); } catch { return json({ error: "not_json" }, 400); }
      const at = new Date().toISOString();
      const id = `ev:${at}-${crypto.randomUUID().slice(0, 8)}`;
      await env.PROBE.put(id, body, { expirationTtl: 60 * 60 * 24 * 30 });
      await env.PROBE.put("last-at", at);
      return json({ ok: true, id });
    }
    if (!isAdmin) return new Response("not found", { status: 404 });

    if (url.pathname === "/plan" && req.method === "PUT") {
      const body = await req.text();
      try { JSON.parse(body); } catch { return json({ error: "not_json" }, 400); }
      await env.PROBE.put("plan", body);
      return json({ ok: true });
    }
    if (url.pathname === "/events" && req.method === "GET") {
      const since = url.searchParams.get("since") || "";
      const listed = await env.PROBE.list({ prefix: "ev:" });
      const keys = listed.keys.map((k) => k.name).filter((n) => n > `ev:${since}`).sort();
      const out = [];
      for (const k of keys.slice(-50)) out.push({ id: k, body: JSON.parse(await env.PROBE.get(k)) });
      return json({ lastAt: await env.PROBE.get("last-at"), events: out });
    }
    return new Response("not found", { status: 404 });
  },
};
