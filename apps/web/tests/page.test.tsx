import { describe, it, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";

const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost/" });
globalThis.window = dom.window as unknown as Window & typeof globalThis;
globalThis.self = dom.window as unknown as Window & typeof globalThis;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, "navigator", { value: dom.window.navigator, configurable: true, writable: true });
globalThis.HTMLElement = dom.window.HTMLElement;
(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

type Me = {
  user: { id: string; email: string; role: string; isOwner: boolean; mustChangePassword: boolean };
  organization: { name: string } | null;
  workspaces: { id: string; name: string; kind: string; description: string; role: string }[];
};
let me: Me;
const calls: string[] = [];
globalThis.fetch = (async (input: RequestInfo | URL) => {
  const url = String(input);
  calls.push(url);
  const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  if (url.includes("/api/auth/me")) return json({ id: "u1", email: me.user.email, role: "brand" });
  if (url === "/api/me") return json(me);
  if (url.includes("/api/workspaces")) return json({ workspaces: [], members: [], candidates: [] });
  if (url.includes("/api/org/members")) {
    return json({ members: [{ id: "u4", email: "sahip@ornek.com", isOwner: true, mustChangePassword: false, workspaces: [] }] });
  }
  if (url.includes("/api/briefs")) return json({ briefs: [] });
  return json({ status: "ok", service: "web", version: "test", timestamp: new Date().toISOString() });
}) as typeof fetch;

const React = await import("react");
const { render, findByTestId, findByText, configure } = await import("@testing-library/react");
// R-03: under machine load the API-driven renders can exceed the 1 s default wait.
configure({ asyncUtilTimeout: 5000 });
const { default: HomePage } = await import("../src/app/page.tsx");

const ws = (id: string, name: string, role: string) => ({ id, name, kind: "creator", description: "", role });

describe("Panel page (spec 0009 AC-13, B-013)", () => {
  beforeEach(() => {
    calls.length = 0;
    try {
      window.localStorage.clear();
    } catch {
      /* storage may be missing */
    }
  });

  it("one navigation with Story and Editör, no Briefler tab (AC-9)", async () => {
    // spec 0010 AC-9 (plan R-2): the Briefler tab is gone until 0011; Story and Editör stay
    me = {
      user: { id: "u1", email: "ece@ornek.com", role: "brand", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [ws("a", "thedidivibe", "editor")],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "story-studio-section");
    assert.equal(container.querySelectorAll("nav").length, 1);
    const tabs = [...container.querySelectorAll("nav button")].map((b) => b.textContent?.trim());
    assert.deepEqual(tabs, ["Story", "Editör"]);
    for (const gone of ["Briefler", "Marka Brief Paneli", "brief-001", "Yeni Kampanya Briefi"]) {
      assert.ok(!container.innerHTML.includes(gone), gone);
    }
    assert.ok(!calls.some((u) => u.includes("/api/briefs")));
    assert.ok(calls.includes("/api/me"));
    unmount();
  });

  it("a member with no workspace role sees only 'no access' (AC-10)", async () => {
    me = {
      user: { id: "u2", email: "eski@ornek.com", role: "creator", isOwner: false, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "no-access");
    assert.equal(container.querySelectorAll("nav button").length, 0);
    assert.equal(container.querySelector("[data-testid='story-studio-section']"), null);
    assert.ok(container.textContent?.includes("BDM Media"));
    unmount();
  });

  it("the first sign-in shows only the password step (AC-4)", async () => {
    me = {
      user: { id: "u3", email: "yeni@ornek.com", role: "creator", isOwner: false, mustChangePassword: true },
      organization: { name: "BDM Media" },
      workspaces: [],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByText(container, "Şifreni belirle");
    assert.equal(container.querySelectorAll("nav button").length, 0);
    assert.equal(container.querySelector("[data-testid='story-studio-section']"), null);
    unmount();
  });

  it("the owner without workspaces is asked for the first one", async () => {
    me = {
      user: { id: "u4", email: "sahip@ornek.com", role: "creator", isOwner: true, mustChangePassword: false },
      organization: { name: "BDM Media" },
      workspaces: [],
    };
    const { container, unmount } = render(React.createElement(HomePage));
    await findByTestId(container, "workspaces-empty");
    assert.ok(container.textContent?.includes("İlk şirketini oluştur"));
    // review M-5: the organization's members are reachable before any workspace exists
    await findByTestId(container, "org-members-panel");
    unmount();
  });
});
