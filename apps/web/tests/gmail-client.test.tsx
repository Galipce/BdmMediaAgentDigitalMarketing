import "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { NextRequest } from "next/server.js";

const { gmailApi, takeGmailReturn } = await import("../src/lib/gmail-client.ts");
const { outreachApi } = await import("../src/lib/outreach-client.ts");
const { middleware } = await import("../src/middleware.ts");

function reply(status: number, body: unknown) {
  return new Response(body === null ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("Gmail client (spec 0014)", () => {
  // spec 0015 (plan A-2): the send body names To and CC (C-7); a forced resend may name none (G-4, A-1)
  it("calls the connection and send paths; the send body carries To, CC and force", async () => {
    const seen: { url: string; method: string; body: unknown }[] = [];
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      seen.push({ url: String(input), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return reply(200, {});
    }) as typeof fetch;
    await gmailApi.get("a/1");
    await gmailApi.connect("a");
    await gmailApi.remove("a");
    await outreachApi.send("a", "b1", "d1", { to: ["pr@lavanta.com"], cc: ["ayse@lavanta.com"] });
    await outreachApi.send("a", "b1", "d1", null, true);
    await outreachApi.markSent("a", "b1", "d1");
    await outreachApi.send("a", "b1", "d1", { to: ["pr@lavanta.com"], cc: [] }, true);
    assert.deepEqual(seen.map((s) => `${s.method} ${s.url}`), [
      "GET /api/workspaces/a%2F1/gmail",
      "POST /api/workspaces/a/gmail/connect",
      "DELETE /api/workspaces/a/gmail",
      "POST /api/workspaces/a/brands/b1/drafts/d1/send",
      "POST /api/workspaces/a/brands/b1/drafts/d1/send",
      "POST /api/workspaces/a/brands/b1/drafts/d1/mark-sent",
      "POST /api/workspaces/a/brands/b1/drafts/d1/send",
    ]);
    assert.deepEqual(seen[3].body, { to: ["pr@lavanta.com"], cc: ["ayse@lavanta.com"] });
    assert.deepEqual(seen[4].body, { force: true });
    assert.deepEqual(seen[6].body, { to: ["pr@lavanta.com"], cc: [], force: true });
  });

  it("a fixed reason code comes back as a tagged failure", async () => {
    globalThis.fetch = (async () => reply(409, { error: { code: "GMAIL_BROKEN", message: "Gmail bağlantısı koptu; Yönetici yeniden bağlamalı.", details: [] } })) as typeof fetch;
    const res = await outreachApi.send("a", "b1", "d1", { to: ["pr@lavanta.com"], cc: [] });
    assert.equal(res.ok, false);
    assert.equal(!res.ok && res.code, "GMAIL_BROKEN");
  });

  it("Google's return: the workspace is remembered, the query leaves the address bar (AC-1)", () => {
    window.history.pushState(null, "", "/?gmail=denied&workspace=w9");
    assert.equal(takeGmailReturn(), "denied");
    assert.equal(window.localStorage.getItem("bdm.lastWorkspace"), "w9");
    assert.equal(window.location.search, "");
    window.history.pushState(null, "", "/?gmail=connected");
    assert.equal(takeGmailReturn(), "connected");
    window.history.pushState(null, "", "/?gmail=<script>");
    assert.equal(takeGmailReturn(), null);
    window.history.pushState(null, "", "/");
    assert.equal(takeGmailReturn(), null);
  });

  it("the callback passes the session gate without a cookie; nothing else under /api/oauth does", () => {
    const back = middleware(new NextRequest("http://localhost:3000/api/oauth/google/callback?state=s&code=c"));
    assert.equal(back.status, 200);
    assert.equal(back.headers.get("location"), null);
    const other = middleware(new NextRequest("http://localhost:3000/api/oauth/google/other"));
    assert.equal(other.status, 307);
  });
});
