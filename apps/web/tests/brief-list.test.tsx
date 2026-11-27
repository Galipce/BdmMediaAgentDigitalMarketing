import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";
import axe from "axe-core";

const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost" });
globalThis.window = dom.window as unknown as Window & typeof globalThis;
globalThis.self = dom.window as unknown as Window & typeof globalThis;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, "navigator", { value: dom.window.navigator, configurable: true, writable: true });
globalThis.HTMLElement = dom.window.HTMLElement;
(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const React = await import("react");
const h = React.createElement;
const { renderToString } = await import("react-dom/server");
const { render, waitFor, configure } = await import("@testing-library/react");
// R-03: under machine load the API-driven renders can exceed the 1 s default wait.
configure({ asyncUtilTimeout: 5000 });
const { default: userEvent } = await import("@testing-library/user-event");
const { BriefList } = await import("../src/components/briefs/brief-list.tsx");
const { BriefsPanel } = await import("../src/components/briefs/briefs-panel.tsx");
const { fakeApi, brief } = await import("./briefs-fixtures.ts");

// jsdom cannot compute colour contrast (docs/conventions.md, Known traps); the
// screenshot gallery proves contrast at SHIP.
const AXE_OPTS = { rules: { "color-contrast": { enabled: false } } };

function html(el: React.ReactElement) {
  return new JSDOM(renderToString(el), { runScripts: "outside-only" }).window.document;
}

describe("BriefList — states (spec 0009 AC-11, AC-13)", () => {
  it("brand list: status badges carry text, newest first as given, applicant count", () => {
    const doc = html(
      h(BriefList, {
        role: "brand",
        state: "loaded",
        briefs: [brief({ status: "submitted", title: "Teslim edilen" }), brief({ id: "b2", status: "published", title: "Yayındaki", applicantCount: 3 })],
      })
    );
    assert.equal(doc.querySelector("h1")?.textContent, "Briefleriniz");
    const titles = [...doc.querySelectorAll("li h2")].map((x) => x.textContent);
    assert.deepEqual(titles, ["Teslim edilen", "Yayındaki"]);
    const pills = [...doc.querySelectorAll("[data-testid='status-pill']")].map((x) => x.textContent);
    assert.deepEqual(pills, ["Durum: Teslim edildi", "Durum: Yayında"]);
    assert.ok(doc.body.textContent?.includes("3 başvuru"));
    assert.ok(doc.body.textContent?.includes("₺18.000,00"));
    assert.ok(doc.querySelector("button")?.textContent?.includes("Yeni brief"));
  });

  it("empty brand account: empty state, no demo briefs (AC-13)", () => {
    const doc = html(h(BriefList, { role: "brand", state: "loaded", briefs: [] }));
    assert.ok(doc.querySelector("[data-testid='briefs-empty-state']"));
    assert.equal(doc.querySelector("#briefs-empty-title")?.textContent, "Henüz briefiniz yok");
    assert.equal(doc.querySelectorAll("li").length, 0);
    for (const demo of ["brief-001", "Kış koleksiyonu", "camp-001"]) assert.ok(!doc.body.innerHTML.includes(demo));
  });

  it("creator empty states differ by view", () => {
    const open = html(h(BriefList, { role: "creator", state: "loaded", view: "open", briefs: [] }));
    assert.equal(open.querySelector("#briefs-empty-title")?.textContent, "Şu an açık brief yok");
    const mine = html(h(BriefList, { role: "creator", state: "loaded", view: "mine", applications: [] }));
    assert.equal(mine.querySelector("#briefs-empty-title")?.textContent, "Henüz başvurunuz yok");
    assert.ok(mine.body.textContent?.includes("Açık brieflere git"));
  });

  it("loading: busy region with screen-reader status", () => {
    const doc = html(h(BriefList, { role: "brand", state: "loading" }));
    const region = doc.querySelector("[data-testid='list-loading']");
    assert.equal(region?.getAttribute("aria-busy"), "true");
    assert.equal(doc.querySelector("[role='status']")?.textContent, "Briefler yükleniyor");
  });

  it("offline: alert with a retry button that calls onRetry", async () => {
    let retried = 0;
    const { getByRole, unmount } = render(h(BriefList, { role: "brand", state: "offline", onRetry: () => retried++ }));
    assert.ok(getByRole("alert").textContent?.includes("Sunucuya ulaşılamıyor."));
    await userEvent.setup({ document }).click(getByRole("button", { name: "Tekrar dene" }));
    assert.equal(retried, 1);
    unmount();
  });

  it("creator 'mine' view shows outcomes; only selected rows open a detail", () => {
    const doc = html(
      h(BriefList, {
        role: "creator",
        state: "loaded",
        view: "mine",
        applications: [
          { outcome: "selected", title: "Seçilen iş", category: "fitness", budgetCents: 975000, deadline: "2027-01-05T09:00:00Z", appliedAt: "2026-11-20T10:00:00Z", briefVisible: true, briefId: "b1", briefStatus: "assigned" },
          { outcome: "not_selected", title: "Seçilmeyen", category: "fashion", budgetCents: 1800000, deadline: "2026-12-12T14:00:00Z", appliedAt: "2026-11-20T10:00:00Z", briefVisible: false },
          { outcome: "brief_cancelled", title: "İptal edilen", category: "fashion", budgetCents: 800000, deadline: "2026-11-30T15:00:00Z", appliedAt: "2026-11-20T10:00:00Z", briefVisible: false },
          { outcome: "withdrawn", title: "Geri çekilen", category: "tech", budgetCents: 550000, deadline: "2026-12-14T09:00:00Z", appliedAt: "2026-11-17T10:00:00Z", briefVisible: false },
          { outcome: "pending", title: "Bekleyen", category: "beauty", budgetCents: 600000, deadline: "2026-12-09T09:00:00Z", appliedAt: "2026-11-21T10:00:00Z", briefVisible: true, briefId: "b5", briefStatus: "published" },
        ],
      })
    );
    const pills = [...doc.querySelectorAll("[data-testid='status-pill']")].map((x) => x.textContent);
    assert.deepEqual(pills, ["Başvuru: Seçildiniz", "Başvuru: Seçilmedi", "Başvuru: Brief iptal edildi", "Başvuru: Geri çekildi", "Başvuru: Başvuru beklemede"]);
    const clickable = [...doc.querySelectorAll("li h2 button")].map((x) => x.textContent);
    assert.deepEqual(clickable, ["Seçilen iş", "Bekleyen"]);
    assert.ok(doc.body.textContent?.includes("brief durumu: Atandı"));
  });

  it("filter narrows the brand list and marks the pressed filter", async () => {
    let chosen = "";
    const { getByRole, unmount } = render(
      h(BriefList, { role: "brand", state: "loaded", filter: "draft", onFilter: (f: string) => (chosen = f), briefs: [brief({ status: "draft", title: "Taslak bir" }), brief({ id: "b2", status: "published", title: "Yayında iki" })] })
    );
    assert.equal(getByRole("button", { name: "Taslak" }).getAttribute("aria-pressed"), "true");
    assert.equal(document.querySelectorAll("li").length, 1);
    await userEvent.setup({ document }).click(getByRole("button", { name: "Yayında" }));
    assert.equal(chosen, "published");
    unmount();
  });

  it("axe-core: brand list, empty and creator lists have no violations (AC-12)", async () => {
    for (const el of [
      h(BriefList, { role: "brand", state: "loaded", briefs: [brief({})] }),
      h(BriefList, { role: "brand", state: "loaded", briefs: [] }),
      h(BriefList, { role: "creator", state: "loaded", view: "open", briefs: [brief({ myApplication: { status: "active", appliedAt: "2026-11-21T10:00:00Z" } })] }),
      h(BriefList, { role: "brand", state: "offline" }),
    ]) {
      const { container, unmount } = render(el);
      const results = await axe.run(container, AXE_OPTS);
      assert.deepEqual(results.violations.map((v) => v.id), []);
      unmount();
    }
  });
});

describe("BriefsPanel — list loading from the API", () => {
  it("shows loading, then the empty state for a new brand (no demo data)", async () => {
    const api = fakeApi({ list: async () => ({ ok: true, data: { briefs: [] } }) });
    const { findByTestId, unmount } = render(h(BriefsPanel, { user: { email: "marka@ornek.com", role: "brand" }, api }));
    assert.ok(document.querySelector("[data-testid='list-loading']"));
    await findByTestId("briefs-empty-state");
    assert.deepEqual(api.calls, ["list:all"]);
    unmount();
  });

  it("creator switches to 'mine' and the panel loads applications", async () => {
    const api = fakeApi({});
    const { getByRole, findByText, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    await waitFor(() => assert.ok(api.calls.includes("list:open")));
    await userEvent.setup({ document }).click(getByRole("button", { name: "Başvurularım ve işlerim" }));
    await findByText("Henüz başvurunuz yok");
    assert.ok(api.calls.includes("myApplications"));
    unmount();
  });

  it("offline list → Tekrar dene reloads", async () => {
    let n = 0;
    const api = fakeApi({
      list: async () => (n++ === 0 ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] } : { ok: true, data: { briefs: [] } }),
    });
    const { findByRole, findByTestId, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    await userEvent.setup({ document }).click(await findByRole("button", { name: "Tekrar dene" }));
    await findByTestId("briefs-empty-state");
    unmount();
  });
});
