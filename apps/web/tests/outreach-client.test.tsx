import "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";

const { outreachApi } = await import("../src/lib/outreach-client.ts");

function reply(status: number, body: unknown) {
  return new Response(body === null ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Outreach client (spec 0013)", () => {
  it("calls the draft paths under the brand with JSON bodies", async () => {
    const seen: { url: string; method: string; body: unknown }[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      seen.push({ url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return reply(200, {});
    }) as typeof fetch;
    await outreachApi.list("a", "b/1");
    await outreachApi.generate("a", "b1", { channel: "dm", language: "en" });
    await outreachApi.get("a", "b1", "d1");
    await outreachApi.edit("a", "b1", "d1", { body: "x" });
    await outreachApi.approve("a", "b1", "d1", 3);
    await outreachApi.duplicate("a", "b1", "d1");
    await outreachApi.remove("a", "b1", "d1");
    assert.deepEqual(seen.map((s) => `${s.method} ${s.url}`), [
      "GET /api/workspaces/a/brands/b%2F1/drafts",
      "POST /api/workspaces/a/brands/b1/drafts",
      "GET /api/workspaces/a/brands/b1/drafts/d1",
      "PATCH /api/workspaces/a/brands/b1/drafts/d1",
      "POST /api/workspaces/a/brands/b1/drafts/d1/approve",
      "POST /api/workspaces/a/brands/b1/drafts/d1/duplicate",
      "DELETE /api/workspaces/a/brands/b1/drafts/d1",
    ]);
    assert.deepEqual(seen[1].body, { channel: "dm", language: "en" });
    assert.deepEqual(seen[4].body, { expectedVersion: 3 });
  });

  it("keeps the reason code and details; a dead upstream reads as offline", async () => {
    globalThis.fetch = (async () =>
      reply(429, { error: { code: "DAILY_LIMIT_REACHED", message: "Bugünkü taslak hakkı doldu.", details: [{ field: "quota", code: "DAILY_LIMIT_REACHED", message: "…", resetsAt: "2026-12-09T21:00:00+00:00" }] } })) as typeof fetch;
    const res = await outreachApi.generate("a", "b1", { channel: "email" });
    assert.equal(!res.ok && res.code, "DAILY_LIMIT_REACHED");
    globalThis.fetch = (async () => new Response("<html>", { status: 502 })) as typeof fetch;
    const down = await outreachApi.list("a", "b1");
    assert.equal(!down.ok && down.offline, true);
    globalThis.fetch = (async () => reply(204, null)) as typeof fetch;
    assert.equal((await outreachApi.remove("a", "b1", "d1")).ok, true);
  });
});
