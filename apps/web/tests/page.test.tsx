import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";

const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost/" });
globalThis.window = dom.window as unknown as Window & typeof globalThis;
globalThis.self = dom.window as unknown as Window & typeof globalThis;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, "navigator", { value: dom.window.navigator, configurable: true, writable: true });
globalThis.HTMLElement = dom.window.HTMLElement;
(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const calls: string[] = [];
globalThis.fetch = (async (input: RequestInfo | URL) => {
  const url = String(input);
  calls.push(url);
  const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  if (url.includes("/api/auth/me")) return json({ id: "u1", email: "yeni.marka@ornek.com", role: "brand" });
  if (url.includes("/api/briefs")) return json({ briefs: [] });
  return json({ status: "ok", service: "web", version: "test", timestamp: new Date().toISOString() });
}) as typeof fetch;

const React = await import("react");
const { render, findByTestId, configure } = await import("@testing-library/react");
// R-03: under machine load the API-driven renders can exceed the 1 s default wait.
configure({ asyncUtilTimeout: 5000 });
const { default: HomePage } = await import("../src/app/page.tsx");

describe("Panel page (spec 0009 AC-13, B-013)", () => {
  it("one navigation, briefs from the API, no demo briefs", async () => {
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "briefs-empty-state");
    assert.equal(container.querySelectorAll("nav").length, 1);
    const tabs = [...container.querySelectorAll("nav button")].map((b) => b.textContent?.trim());
    assert.deepEqual(tabs, ["Briefler", "Story", "Editör"]);
    for (const gone of ["Marka Brief Paneli", "AI Kanca & Story Stüdyosu", "brief-001", "Yeni Kampanya Briefi"]) {
      assert.ok(!container.innerHTML.includes(gone), gone);
    }
    assert.ok(calls.some((u) => u === "/api/briefs"));
    unmount();
  });
});
