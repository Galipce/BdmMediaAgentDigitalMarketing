import "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";

const { brandsApi, searchKey, formatDateTime } = await import("../src/lib/brands-client.ts");

function reply(status: number, body: unknown) {
  return new Response(body === null ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Brands client (spec 0012)", () => {
  it("calls the brand paths under the workspace with JSON bodies", async () => {
    const seen: { url: string; method: string; body: unknown }[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      seen.push({ url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return reply(200, {});
    }) as typeof fetch;
    await brandsApi.list("a");
    await brandsApi.create("a", { name: "Lavanta" });
    await brandsApi.get("a", "b/1");
    await brandsApi.edit("a", "b1", { note: "" });
    await brandsApi.stage("a", "b1", "agreed", "negotiating");
    await brandsApi.remove("a", "b1");
    assert.deepEqual(seen.map((s) => `${s.method} ${s.url}`), [
      "GET /api/workspaces/a/brands",
      "POST /api/workspaces/a/brands",
      "GET /api/workspaces/a/brands/b%2F1",
      "PATCH /api/workspaces/a/brands/b1",
      "POST /api/workspaces/a/brands/b1/stage",
      "DELETE /api/workspaces/a/brands/b1",
    ]);
    assert.deepEqual(seen[1].body, { name: "Lavanta" });
    assert.deepEqual(seen[4].body, { to: "agreed", expectedStage: "negotiating" });
    // no brand request goes to the removed brief paths (AC-13)
    assert.ok(!seen.some((s) => s.url.includes("briefs")));
  });

  it("keeps the reason code and the extra detail keys; a dead upstream reads as offline; 204 is ok", async () => {
    globalThis.fetch = (async () =>
      reply(409, {
        error: {
          code: "BRAND_TAKEN",
          message: "Bu adla bir marka bu şirkette zaten kayıtlı.",
          details: [{ field: "name", code: "BRAND_TAKEN", message: "…", brandId: "b1", brandName: "Lavanta" }],
        },
      })) as typeof fetch;
    const res = await brandsApi.create("a", { name: "lavanta" });
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.code, "BRAND_TAKEN");
      assert.equal(res.status, 409);
      assert.equal((res.details[0] as { brandId?: string }).brandId, "b1");
    }
    globalThis.fetch = (async () => new Response("<html>", { status: 502 })) as typeof fetch;
    const down = await brandsApi.list("a");
    assert.equal(!down.ok && down.offline, true);
    globalThis.fetch = (async () => { throw new TypeError("network"); }) as typeof fetch;
    const gone = await brandsApi.list("a");
    assert.equal(!gone.ok && gone.code, "OFFLINE");
    globalThis.fetch = (async () => reply(204, null)) as typeof fetch;
    assert.equal((await brandsApi.remove("a", "b1")).ok, true);
  });

  it("search key ignores case with Turkish rules, spaces and a leading @; times are Turkey time", () => {
    assert.equal(searchKey("  İPEK "), "ipek");
    assert.equal(searchKey("@Lavanta.Co"), "lavanta.co");
    // review round 1 M-1: every form of i is one letter, as the server's name_key
    for (const [a, b] of [["IKEA", "ikea"], ["IŞIK", "ışık"], ["ISIK", "isik"], ["İPEK", "ıpek"]]) {
      assert.equal(searchKey(a), searchKey(b), `${a} = ${b}`);
    }
    assert.ok(searchKey("Instagram Shop").includes(searchKey("INSTAGRAM")));
    // 21:30 UTC is 00:30 the next day in Istanbul (UTC+3)
    assert.ok(formatDateTime("2026-12-07T21:30:00Z").includes("8 Ara"));
    assert.ok(formatDateTime("2026-12-07T21:30:00Z").includes("00:30"));
  });
});
