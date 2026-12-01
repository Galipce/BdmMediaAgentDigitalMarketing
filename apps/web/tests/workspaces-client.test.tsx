import "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";

const { workspacesApi, fieldErrors } = await import("../src/lib/workspaces-client.ts");

function reply(status: number, body: unknown) {
  return new Response(body === null ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Workspaces client (spec 0010)", () => {
  it("calls the API paths with JSON bodies", async () => {
    const seen: { url: string; method: string; body: unknown }[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      seen.push({ url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return reply(200, {});
    }) as typeof fetch;
    await workspacesApi.me();
    await workspacesApi.create({ name: "thedidivibe", kind: "creator" });
    await workspacesApi.edit("a/b", { description: "" });
    await workspacesApi.setRole("a", "u", "viewer");
    await workspacesApi.removeMember("u");
    assert.deepEqual(seen.map((s) => `${s.method} ${s.url}`), [
      "GET /api/me",
      "POST /api/workspaces",
      "PATCH /api/workspaces/a%2Fb",
      "PUT /api/workspaces/a/members/u",
      "DELETE /api/org/members/u",
    ]);
    assert.deepEqual(seen[3].body, { role: "viewer" });
  });

  it("returns the server's reason code and field errors; a dead upstream reads as offline", async () => {
    globalThis.fetch = (async () =>
      reply(422, { error: { code: "VALIDATION_FAILED", message: "Girilen bilgiler geçersiz.", details: [{ field: "name", code: "NAME_LENGTH", message: "Şirket adı…" }] } })) as typeof fetch;
    const res = await workspacesApi.create({ name: "", kind: "creator" });
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.code, "VALIDATION_FAILED");
      assert.deepEqual(fieldErrors(res), { name: "Şirket adı…" });
    }
    globalThis.fetch = (async () => new Response("<html>", { status: 500 })) as typeof fetch;
    const down = await workspacesApi.list();
    assert.equal(!down.ok && down.offline, true);
    globalThis.fetch = (async () => reply(204, null)) as typeof fetch;
    assert.equal((await workspacesApi.removeFromWorkspace("a", "u")).ok, true);
  });
});
