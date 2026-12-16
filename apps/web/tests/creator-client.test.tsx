import "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { NextRequest } from "next/server.js";
import { analysisOf, igConnection } from "./creator-fixtures.ts";

const { creatorApi, instagramApi, isInstagramConsentUrl, takeInstagramReturn } = await import("../src/lib/creator-client.ts");
const { middleware } = await import("../src/middleware.ts");

function reply(status: number, body: unknown) {
  return new Response(body === null ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Creator x Marka client (spec 0018)", () => {
  it("calls the connection and analysis paths", async () => {
    const seen: string[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      seen.push(`${init?.method ?? "GET"} ${String(input)}`);
      const url = String(input);
      if (url.endsWith("/connect")) return reply(200, { authorizationUrl: "https://www.facebook.com/dialog/oauth?config_id=2&state=s" });
      if (url.includes("/creator/analysis")) return reply(200, { analysis: null, remainingToday: 3, running: false });
      return reply(200, { connection: igConnection() });
    }) as typeof fetch;
    assert.equal((await instagramApi.get("a/1")).ok, true);
    assert.equal((await instagramApi.connect("a")).ok, true);
    assert.equal((await instagramApi.remove("a")).ok, true);
    assert.equal((await creatorApi.get("a")).ok, true);
    assert.equal((await creatorApi.start("a")).ok, true);
    assert.deepEqual(seen, [
      "GET /api/workspaces/a%2F1/instagram",
      "POST /api/workspaces/a/instagram/connect",
      "DELETE /api/workspaces/a/instagram",
      "GET /api/workspaces/a/creator/analysis",
      "POST /api/workspaces/a/creator/analysis",
    ]);
  });

  it("an answer that does not match the shared schema is an error, not shown (B-026 lesson)", async () => {
    const answers: unknown[] = [
      { connection: { ...igConnection(), accessToken: "IGQ-GIZLI" } },
      { analysis: { ...analysisOf(), captions: ["ham metin"] }, remainingToday: 2, running: false },
      { analysis: null, remainingToday: 9, running: false },
    ];
    let i = 0;
    globalThis.fetch = (async () => reply(200, answers[i++])) as typeof fetch;
    for (const res of [await instagramApi.get("a"), await creatorApi.get("a"), await creatorApi.start("a")]) {
      assert.equal(res.ok, false);
      if (!res.ok) assert.equal(res.code, "BAD_RESPONSE");
    }
  });

  it("server errors pass through with their code and message", async () => {
    globalThis.fetch = (async () => reply(429, { error: { code: "ANALYSIS_LIMIT", message: "Bugünkü 3 analiz hakkı doldu.", details: [] } })) as typeof fetch;
    const res = await creatorApi.start("a");
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.code, "ANALYSIS_LIMIT");
      assert.equal(res.status, 429);
    }
  });

  it("only Instagram's own consent page is followed", () => {
    assert.equal(isInstagramConsentUrl("https://www.facebook.com/dialog/oauth?client_id=1&config_id=2&state=x"), true);
    // review Revision 2 BLOCKER-1: only Meta's Unified Login dialog, exactly
    assert.equal(isInstagramConsentUrl("https://www.facebook.com.kotu.example/dialog/oauth?x=1"), false);
    assert.equal(isInstagramConsentUrl("http://www.facebook.com/dialog/oauth?x=1"), false);
    assert.equal(isInstagramConsentUrl("https://www.facebook.com/dialog/oauthx?x=1"), false);
    assert.equal(isInstagramConsentUrl("https://www.facebook.com/v27.0/other?x=1"), false);
    assert.equal(isInstagramConsentUrl("https://www.instagram.com/oauth/authorize?x=1"), false); // the old address
  });

  it("the callback return: read, remembered and taken out of the address bar (AC-1)", () => {
    window.history.replaceState(null, "", "/?instagram=not_professional&workspace=w-9");
    assert.equal(takeInstagramReturn(), "not_professional");
    assert.equal(window.location.search, "");
    assert.equal(window.localStorage.getItem("bdm.lastWorkspace"), "w-9");
    window.history.replaceState(null, "", "/?instagram=uydurma");
    assert.equal(takeInstagramReturn(), null);
    window.history.replaceState(null, "", "/");
    assert.equal(takeInstagramReturn(), null);
  });

  it("middleware: only Instagram's return path and the data-deletion page are open without a session", () => {
    assert.equal(middleware(new NextRequest("http://localhost:3000/api/oauth/instagram/callback?state=s&code=k")).status, 200);
    assert.equal(middleware(new NextRequest("http://localhost:3000/veri-silme")).status, 200);
    for (const closed of ["/api/oauth/instagram/other", "/veri-silme/alt", "/api/workspaces/a/instagram"]) {
      const res = middleware(new NextRequest(`http://localhost:3000${closed}`));
      assert.equal(res.headers.get("location"), "http://localhost:3000/giris", closed);
    }
  });

  it("the API proxy waits longer than the 90-second analysis (A-5, review H-1)", async () => {
    const { default: config } = await import("../next.config.js");
    // Next's rewrite proxy gives up after 30 s unless told otherwise
    assert.ok((config.experimental?.proxyTimeout ?? 30_000) > 90_000);
    const rules = await config.rewrites!();
    assert.ok(Array.isArray(rules) && rules.some((r) => r.source === "/api/workspaces/:path*"));
  });
});
