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
const { render, waitFor, configure } = await import("@testing-library/react");
// R-03: under machine load the API-driven renders can exceed the 1 s default wait.
configure({ asyncUtilTimeout: 5000 });
const { default: userEvent } = await import("@testing-library/user-event");
const { BriefDetail } = await import("../src/components/briefs/brief-detail.tsx");
const { BriefsPanel } = await import("../src/components/briefs/briefs-panel.tsx");
const { fakeApi, brief } = await import("./briefs-fixtures.ts");

const AXE_OPTS = { rules: { "color-contrast": { enabled: false } } };
const applicants = [
  { creatorId: "c1", email: "deniz.creator@ornek.com", appliedAt: "2026-11-22T14:20:00Z" },
  { creatorId: "c2", email: "ayse.creator@ornek.com", appliedAt: "2026-11-22T15:02:00Z" },
];
const brandProps = { role: "brand" as const, userEmail: "marka@ornek.com" };
const creatorProps = { role: "creator" as const, userEmail: "deniz.creator@ornek.com" };

describe("BriefDetail — brand states (AC-11)", () => {
  it("published with applicants: one 'Ata' per applicant, labelled with the email", () => {
    const { getAllByRole, getByText, unmount } = render(h(BriefDetail, { ...brandProps, brief: brief({}), applicants }));
    assert.ok(getByText("Başvuranlar (2)"));
    const assign = getAllByRole("button", { name: /adlı creator’ı ata$/ });
    assert.deepEqual(assign.map((b) => b.getAttribute("aria-label")), ["deniz.creator@ornek.com adlı creator’ı ata", "ayse.creator@ornek.com adlı creator’ı ata"]);
    assert.ok(getAllByRole("button", { name: "Briefi iptal et" }));
    unmount();
  });

  it("published without applicants: empty applicants state", () => {
    const { getByText, unmount } = render(h(BriefDetail, { ...brandProps, brief: brief({}), applicants: [] }));
    assert.ok(getByText("Henüz başvuru yok"));
    unmount();
  });

  it("submitted: delivery link, approve and revision; busy disables both and announces", () => {
    const b = brief({ status: "submitted", assignedCreatorEmail: "deniz.creator@ornek.com", deliverableUrl: "https://example.com/teslimat" });
    const idle = render(h(BriefDetail, { ...brandProps, brief: b }));
    assert.equal(idle.getByRole("link", { name: "https://example.com/teslimat" }).getAttribute("rel"), "noopener noreferrer");
    assert.ok(idle.getByRole("button", { name: "Onayla" }));
    idle.unmount();
    const busy = render(h(BriefDetail, { ...brandProps, brief: b, busy: "approve" }));
    assert.equal((busy.getByRole("button", { name: "Onaylanıyor…" }) as HTMLButtonElement).disabled, true);
    assert.equal((busy.getByRole("button", { name: "Revizyon iste" }) as HTMLButtonElement).disabled, true);
    assert.ok(busy.getByRole("status").textContent?.includes("İşlem gönderiliyor"));
    busy.unmount();
  });

  it("rejected and changed notices are alerts", () => {
    const r = render(h(BriefDetail, { ...brandProps, brief: brief({}), notice: { kind: "rejected", message: "Yalnızca bu briefe etkin başvurusu olan bir creator atanabilir." } }));
    assert.ok(r.getByRole("alert").textContent?.includes("etkin başvurusu olan"));
    r.unmount();
    const c = render(h(BriefDetail, { ...creatorProps, brief: brief({ status: "cancelled", assignedCreatorId: "me" }), notice: { kind: "changed" } }));
    assert.ok(c.getByRole("alert").textContent?.includes("Brief bu arada değişti."));
    assert.ok(c.getByText("Teslim alınmıyor"));
    c.unmount();
  });

  it("not found and forbidden look the same", () => {
    const { getByRole, unmount } = render(h(BriefDetail, { ...brandProps, notFound: true }));
    assert.equal(getByRole("heading", { level: 1 }).textContent, "Brief bulunamadı");
    unmount();
  });
});

describe("BriefDetail — creator states (AC-11)", () => {
  it("apply: privacy note names the creator's e-mail and describes the button", () => {
    const { getByRole, unmount } = render(h(BriefDetail, { ...creatorProps, brief: brief({}) }));
    const apply = getByRole("button", { name: "Başvur" });
    assert.equal(apply.getAttribute("aria-describedby"), "apply-privacy");
    assert.ok(document.getElementById("apply-privacy")?.textContent?.includes("deniz.creator@ornek.com"));
    unmount();
  });

  it("applied: status and withdraw", () => {
    const { getByRole, unmount } = render(h(BriefDetail, { ...creatorProps, brief: brief({ myApplication: { status: "active", appliedAt: "2026-11-21T11:12:00Z" } }) }));
    assert.ok(getByRole("status").textContent?.includes("Başvurdunuz"));
    assert.ok(getByRole("button", { name: "Başvuruyu geri çek" }));
    unmount();
  });

  it("assigned: delivery form with a field error tied to the input", () => {
    const { getByLabelText, unmount } = render(h(BriefDetail, { ...creatorProps, brief: brief({ status: "assigned" }), urlError: "Teslimat linki geçerli bir http veya https URL'si olmalıdır" }));
    const input = getByLabelText("Teslimat bağlantısı");
    assert.equal(input.getAttribute("aria-invalid"), "true");
    assert.ok((input.getAttribute("aria-describedby") ?? "").includes("d-url-error"));
    unmount();
  });

  it("axe-core: brand and creator detail states have no violations (AC-12)", async () => {
    for (const el of [
      h(BriefDetail, { ...brandProps, brief: brief({}), applicants }),
      h(BriefDetail, { ...brandProps, brief: brief({ status: "submitted", assignedCreatorEmail: "d@o.com", deliverableUrl: "https://example.com/v" }) }),
      h(BriefDetail, { ...creatorProps, brief: brief({}) }),
      h(BriefDetail, { ...creatorProps, brief: brief({ status: "assigned" }), urlError: "Geçersiz bağlantı" }),
      h(BriefDetail, { ...brandProps, notFound: true }),
    ]) {
      const { container, unmount } = render(el);
      const results = await axe.run(container, AXE_OPTS);
      assert.deepEqual(results.violations.map((v) => v.id), []);
      unmount();
    }
  });
});

describe("BriefsPanel — detail actions against the API", () => {
  it("keyboard creator flow: open a brief from the list and apply (AC-12)", async () => {
    const open = brief({});
    let applied = false;
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [open] } }),
      get: async () => ({ ok: true, data: { brief: applied ? { ...open, myApplication: { status: "active", appliedAt: "2026-11-23T08:00:00Z" } } : open } }),
      apply: async () => {
        applied = true;
        return { ok: true, data: {} };
      },
    });
    const user = userEvent.setup({ document });
    const { findByRole, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    const title = await findByRole("button", { name: "Kış koleksiyonu tanıtımı" });
    title.focus();
    await user.keyboard("{Enter}");
    const applyBtn = await findByRole("button", { name: "Başvur" });
    applyBtn.focus();
    await user.keyboard("{Enter}");
    await findByRole("button", { name: "Başvuruyu geri çek" });
    assert.ok(api.calls.includes("apply"));
    unmount();
  });

  it("BRIEF_CHANGED shows the current brief; the transition sent the status it saw", async () => {
    const assigned = brief({ status: "assigned", assignedCreatorId: "me" });
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [assigned] } }),
      get: async () => ({ ok: true, data: { brief: assigned } }),
      transition: async () => ({ ok: false, status: 409, offline: false, code: "BRIEF_CHANGED", message: "Brief bu arada değişti.", details: [], brief: { ...assigned, status: "cancelled" } }),
    });
    const user = userEvent.setup({ document });
    const { findByRole, findByText, findByLabelText, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await user.type(await findByLabelText("Teslimat bağlantısı"), "https://example.com/v");
    await user.click(await findByRole("button", { name: "Teslim et" }));
    await findByText("Brief bu arada değişti.");
    await findByText("Teslim alınmıyor");
    const args = api.args.transition as unknown[];
    assert.deepEqual(args.slice(1), ["submitted", "assigned", { deliverableUrl: "https://example.com/v" }]);
    unmount();
  });

  it("brand assigns an applicant; a second click while sending is ignored", async () => {
    const pub = brief({});
    let resolve!: (v: unknown) => void;
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [pub] } }),
      get: async () => ({ ok: true, data: { brief: pub } }),
      applicants: async () => ({ ok: true, data: { applicants } }),
      transition: () => new Promise((r) => (resolve = r)) as never,
    });
    const user = userEvent.setup({ document });
    const { findByRole, findAllByRole, findByText, unmount } = render(h(BriefsPanel, { user: { email: "marka@ornek.com", role: "brand" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    const [first] = await findAllByRole("button", { name: /adlı creator’ı ata$/ });
    await user.click(first);
    await user.click(first);
    assert.equal(api.calls.filter((c) => c.startsWith("transition")).length, 1);
    resolve({ ok: true, data: { brief: { ...pub, status: "assigned", assignedCreatorEmail: "deniz.creator@ornek.com" } } });
    await findByText("Üretimde");
    await waitFor(() => assert.ok(document.body.textContent?.includes("deniz.creator@ornek.com")));
    unmount();
  });

  it("404 from the API shows the not-found view", async () => {
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [brief({})] } }),
      get: async () => ({ ok: false, status: 404, offline: false, code: "BRIEF_NOT_FOUND", message: "Brief bulunamadı", details: [] }),
    });
    const user = userEvent.setup({ document });
    const { findByRole, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    assert.equal((await findByRole("heading", { level: 1 })).textContent, "Brief bulunamadı");
    unmount();
  });

  it("opening offline: alert with Tekrar dene instead of an endless skeleton; retry loads (review M-1)", async () => {
    let n = 0;
    const open = brief({});
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [open] } }),
      get: async () => (n++ === 0 ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] } : { ok: true, data: { brief: open } }),
    });
    const user = userEvent.setup({ document });
    const { findByRole, findByTestId, queryByTestId, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await findByTestId("detail-open-failed");
    assert.equal(queryByTestId("detail-loading"), null);
    assert.ok((await findByRole("alert")).textContent?.includes("Sunucuya ulaşılamıyor."));
    await user.click(await findByRole("button", { name: "Tekrar dene" }));
    await findByTestId("brief-detail");
    assert.deepEqual(api.calls.filter((c) => c.startsWith("get")).length, 2);
    unmount();
  });

  it("opening with a non-404 rejection shows the rejected alert (review M-1)", async () => {
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [brief({})] } }),
      get: async () => ({ ok: false, status: 500, offline: false, code: "INTERNAL", message: "Beklenmeyen bir hata oluştu.", details: [] }),
    });
    const user = userEvent.setup({ document });
    const { findByRole, findByTestId, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await findByTestId("detail-open-failed");
    assert.ok((await findByRole("alert")).textContent?.includes("Beklenmeyen bir hata oluştu."));
    unmount();
  });

  it("offline during an action keeps the brief and offers Tekrar dene (review M-1)", async () => {
    let retried = 0;
    const { getByRole, unmount } = render(h(BriefDetail, { ...brandProps, brief: brief({}), notice: { kind: "offline" }, onRetry: () => retried++ }));
    await userEvent.setup({ document }).click(getByRole("button", { name: "Tekrar dene" }));
    assert.equal(retried, 1);
    unmount();
  });

  it("action offline → Tekrar dene re-sends the action, not only a reload (review round 2 Low-2)", async () => {
    let applies = 0;
    const open = brief({});
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [open] } }),
      get: async () => ({ ok: true, data: { brief: open } }),
      apply: async () =>
        applies++ === 0 ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] } : { ok: true, data: { application: { status: "active" } } },
    });
    const user = userEvent.setup({ document });
    const { findByRole, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await user.click(await findByRole("button", { name: "Başvur" }));
    assert.ok((await findByRole("alert")).textContent?.includes("Sunucuya ulaşılamıyor."));
    await user.click(await findByRole("button", { name: "Tekrar dene" }));
    await waitFor(() => assert.equal(applies, 2));
    assert.equal(api.calls.filter((c) => c === "apply").length, 2, "the apply was sent again");
    unmount();
  });

  it("submit offline → Tekrar dene re-sends the same deliverableUrl; focus on the heading (review round 3 I-2)", async () => {
    let sends = 0;
    const assigned = brief({ status: "assigned", assignedCreatorId: "me" });
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [assigned] } }),
      get: async () => ({ ok: true, data: { brief: assigned } }),
      transition: async () =>
        sends++ === 0
          ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] }
          : { ok: true, data: { brief: { ...assigned, status: "submitted", deliverableUrl: "https://example.com/v" } } },
    });
    const user = userEvent.setup({ document });
    const { findByRole, findByLabelText, findByText, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await user.type(await findByLabelText("Teslimat bağlantısı"), "https://example.com/v");
    await user.click(await findByRole("button", { name: "Teslim et" }));
    assert.ok((await findByRole("alert")).textContent?.includes("Sunucuya ulaşılamıyor."));
    await user.click(await findByRole("button", { name: "Tekrar dene" }));
    await findByText("Teslimatınız");
    assert.equal(sends, 2);
    const args = api.args.transition as unknown[];
    assert.deepEqual(args.slice(1), ["submitted", "assigned", { deliverableUrl: "https://example.com/v" }]);
    await waitFor(() => assert.equal(document.activeElement?.tagName, "H1"));
    unmount();
  });

  it("apply ok but the reload offline → Tekrar dene only reloads, no second apply (review round 3 L-1)", async () => {
    let gets = 0;
    const open = brief({});
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [open] } }),
      // 1st get opens the detail, 2nd (after the apply) is offline, later ones succeed.
      get: async () => (gets++ === 1 ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] } : { ok: true, data: { brief: open } }),
    });
    const user = userEvent.setup({ document });
    const { findByRole, findByTestId, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await user.click(await findByRole("button", { name: "Başvur" }));
    assert.ok((await findByRole("alert")).textContent?.includes("Sunucuya ulaşılamıyor."));
    await user.click(await findByRole("button", { name: "Tekrar dene" }));
    await findByTestId("brief-detail");
    await waitFor(() => assert.equal(gets, 3));
    assert.equal(api.calls.filter((c) => c === "apply").length, 1, "the apply was not sent again");
    unmount();
  });

  it("axe-core: open-failed states have no violations (review M-1)", async () => {
    for (const el of [
      h(BriefDetail, { ...brandProps, notice: { kind: "offline" }, onRetry: () => {} }),
      h(BriefDetail, { ...brandProps, notice: { kind: "rejected", message: "Beklenmeyen bir hata oluştu." } }),
    ]) {
      const { container, unmount } = render(el);
      const results = await axe.run(container, AXE_OPTS);
      assert.deepEqual(results.violations.map((v) => v.id), []);
      unmount();
    }
  });
});

describe("BriefsPanel — focus follows the screen (review I-2, AC-12)", () => {
  it("list → detail → list: focus lands on each new heading; Tab from the heading reaches 'Başvur'", async () => {
    const open = brief({});
    const api = fakeApi({ list: async () => ({ ok: true, data: { briefs: [open] } }), get: async () => ({ ok: true, data: { brief: open } }) });
    const user = userEvent.setup({ document });
    const { findByRole, unmount } = render(h(BriefsPanel, { user: { email: "deniz.creator@ornek.com", role: "creator" }, api }));
    const title = await findByRole("button", { name: "Kış koleksiyonu tanıtımı" });
    assert.notEqual(document.activeElement?.tagName, "H1", "no focus jump on first load");
    title.focus();
    await user.keyboard("{Enter}");
    await waitFor(() => assert.equal(document.activeElement?.tagName, "H1"));
    assert.equal(document.activeElement?.textContent, "Kış koleksiyonu tanıtımı");
    let reached = false;
    for (let i = 0; i < 8 && !reached; i++) {
      await user.tab();
      // Read through a fresh Element: the earlier assert.equal narrowed textContent's type.
      const focused: Element | null = document.activeElement;
      reached = focused?.textContent === "Başvur";
    }
    assert.ok(reached, "Tab order from the heading reaches the apply button");
    await user.click(await findByRole("button", { name: /‹ Briefler/ }));
    await waitFor(() => assert.equal(document.activeElement?.tagName, "H1"));
    assert.ok(document.activeElement?.textContent?.length);
    unmount();
  });

  it("brand opens the create form: focus on 'Yeni brief' heading", async () => {
    const api = fakeApi({ list: async () => ({ ok: true, data: { briefs: [] } }) });
    const user = userEvent.setup({ document });
    const { findAllByRole, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    const [create] = await findAllByRole("button", { name: /Yeni brief/ });
    await user.click(create);
    await waitFor(() => assert.equal(document.activeElement?.textContent, "Yeni brief"));
    assert.equal(document.activeElement?.tagName, "H1");
    unmount();
  });

  it("opening offline → Enter on Tekrar dene: focus lands on the loaded brief's heading (review round 2 Low-1)", async () => {
    let n = 0;
    const open = brief({});
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [open] } }),
      get: async () => (n++ === 0 ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "x", details: [] } : { ok: true, data: { brief: open } }),
    });
    const user = userEvent.setup({ document });
    const { findByRole, findByTestId, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    await user.click(await findByRole("button", { name: "Kış koleksiyonu tanıtımı" }));
    await findByTestId("detail-open-failed");
    (await findByRole("button", { name: "Tekrar dene" })).focus();
    await user.keyboard("{Enter}");
    await findByTestId("brief-detail");
    await waitFor(() => assert.equal(document.activeElement?.tagName, "H1"));
    const focused: Element | null = document.activeElement;
    assert.equal(focused?.textContent, "Kış koleksiyonu tanıtımı");
    unmount();
  });
});
