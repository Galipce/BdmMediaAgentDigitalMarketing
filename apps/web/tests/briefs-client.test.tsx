import { describe, it } from "node:test";
import assert from "node:assert/strict";

const { briefsApi, localToOffsetIso, tlToCents, formatCents } = await import("../src/lib/briefs-client.ts");

function respond(status: number, body: unknown) {
  globalThis.fetch = (async () =>
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } })) as typeof fetch;
}

describe("briefs-client — money and time (spec 0009 G-5, R-7)", () => {
  it("TL text → kuruş integers, never floats", () => {
    assert.equal(tlToCents("18.000"), 1_800_000);
    assert.equal(tlToCents("18000"), 1_800_000);
    assert.equal(tlToCents("18.000,5"), 1_800_050);
    assert.equal(tlToCents("₺ 1"), 100);
    assert.equal(tlToCents("10.000.000"), 1_000_000_000);
    for (const bad of ["", "1,234", "18.00", "abc", "1.5.0", "-5"]) assert.ok(Number.isNaN(tlToCents(bad)), bad);
    assert.equal(formatCents(1_800_050), "₺18.000,50");
  });

  it("datetime-local → ISO with the viewer's offset", () => {
    assert.equal(localToOffsetIso("2026-12-12T17:00", 180), "2026-12-12T17:00:00+03:00");
    assert.equal(localToOffsetIso("2026-12-12T17:00", -300), "2026-12-12T17:00:00-05:00");
    assert.equal(localToOffsetIso("2026-12-12T17:00", 0), "2026-12-12T17:00:00+00:00");
    assert.equal(localToOffsetIso("12.12.2026 17:00", 180), null);
  });
});

describe("briefs-client — results", () => {
  it("success returns data", async () => {
    respond(200, { briefs: [] });
    const r = await briefsApi.list();
    assert.deepEqual(r, { ok: true, data: { briefs: [] } });
  });

  it("an API error keeps code, message, details and the current brief", async () => {
    respond(409, { error: { code: "BRIEF_CHANGED", message: "Brief bu arada değişti.", details: [] }, brief: { id: "b1", status: "cancelled" } });
    const r = await briefsApi.transition("b1", "submitted", "assigned", { deliverableUrl: "https://e.co" });
    assert.equal(r.ok, false);
    if (r.ok) return;
    assert.equal(r.code, "BRIEF_CHANGED");
    assert.equal(r.offline, false);
    assert.equal(r.brief?.status, "cancelled");
  });

  it("a network failure or a bodyless 500 (rewrite target down) is 'offline'", async () => {
    globalThis.fetch = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof fetch;
    const a = await briefsApi.get("b1");
    assert.equal(a.ok === false && a.offline, true);
    globalThis.fetch = (async () => new Response("Internal Server Error", { status: 500 })) as typeof fetch;
    const b = await briefsApi.get("b1");
    assert.equal(b.ok === false && b.offline, true);
  });

  it("requests send JSON bodies and the expected status", async () => {
    let seen: { url: string; init?: RequestInit } | undefined;
    globalThis.fetch = (async (url: RequestInfo | URL, init?: RequestInit) => {
      seen = { url: String(url), init };
      return new Response(JSON.stringify({ brief: {} }), { status: 200 });
    }) as typeof fetch;
    await briefsApi.transition("b/1", "approved", "submitted");
    assert.equal(seen?.url, "/api/briefs/b%2F1/transitions");
    assert.equal(seen?.init?.method, "POST");
    assert.deepEqual(JSON.parse(String(seen?.init?.body)), { to: "approved", expectedStatus: "submitted" });
  });
});
