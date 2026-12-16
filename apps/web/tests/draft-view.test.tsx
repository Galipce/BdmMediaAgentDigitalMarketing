import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { brand, failure, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach, makeDraft } from "./outreach-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findAllByTestId, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { DraftView } = await import("../src/components/outreach/draft-view.tsx");
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const APPROVED = makeDraft("d2", { status: "approved", approvedBy: "sahip@ornek.com", approvedAt: "2026-12-09T08:42:00Z" });

function view(props: Record<string, unknown> = {}) {
  return render(
    React.createElement(DraftView, {
      draft: makeDraft("d1"), brandName: "Lavanta Kozmetik", brandStage: "candidate", canWrite: true, canApprove: true,
      saving: false, deleting: false, approveConflict: false, error: null, stageSaving: false, stageConflict: null,
      onSave: noop, onApprove: noop, onDuplicate: noop, onDelete: noop, onAcceptStage: noop, ...props,
    }),
  );
}

function setClipboard(writeText: ((t: string) => Promise<void>) | null) {
  Object.defineProperty(globalThis.navigator, "clipboard", { value: writeText ? { writeText } : undefined, configurable: true });
}

async function panelOn(draftId: string, role: "manager" | "editor" = "editor", brandStage: "candidate" | "contacted" = "candidate", stageOverride?: unknown) {
  const out = fakeOutreach([makeDraft("d1"), APPROVED]);
  const brands = fakeApi([brand("b1", "Lavanta Kozmetik", brandStage)], stageOverride ? { stage: stageOverride } : {});
  const changed: unknown[] = [];
  const v = render(React.createElement(OutreachPanel, { workspace: wsOf(role), brand: brand("b1", "Lavanta Kozmetik", brandStage), onBack: noop, onBrandChanged: (d: unknown) => changed.push(d), onDenied: noop, api: out.api, brands: brands.api }));
  await findAllByTestId(v.container, "draft-row");
  const idx = draftId === "d1" ? 1 : 0;
  fireEvent.click(v.container.querySelectorAll("[data-testid='draft-row']")[idx]);
  const dv = await findByTestId(v.container, "draft-view");
  await tick();
  return { ...v, dv, out, brands, changed };
}

describe("Draft view (spec 0013)", () => {
  it("renders html as plain text (G-10): no element, no link from the AI's text", async () => {
    const draft = { ...APPROVED, subject: "<b>Konu</b>", body: "<a href='https://kotu.example'>tıkla</a>\n<script>x()</script>" };
    const { container, unmount } = view({ draft, canWrite: false });
    const body = container.querySelector("[data-testid='draft-body']")!;
    assert.equal(body.textContent, draft.body);
    assert.equal(body.querySelector("a, script, b"), null);
    assert.equal(container.querySelector("[data-testid='draft-subject']")?.textContent, "<b>Konu</b>");
    assert.equal(container.querySelectorAll("a").length, 0);
    unmount();
  });

  it("edit, save; approve only with nothing unsaved; text limits on the fields", async () => {
    const saved: unknown[] = [];
    let approved = 0;
    const { container, unmount } = view({ onSave: (i: unknown) => saved.push(i), onApprove: () => approved++ });
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.change(container.querySelector("#dd-body")!, { target: { value: "Yeni metin " } });
    assert.ok(container.textContent?.includes("Onaylamadan önce kaydedin."));
    fireEvent.click(byText(container, "Onayla")!);
    assert.equal(approved, 0);
    fireEvent.click(byText(container, "Kaydet")!);
    assert.deepEqual(saved, [{ subject: "Yaz koleksiyonu için iş birliği", body: "Yeni metin" }]);
    fireEvent.change(container.querySelector("#dd-subject")!, { target: { value: "k".repeat(151) } });
    assert.equal(container.querySelector("#dd-subject")?.getAttribute("aria-invalid"), "true");
    assert.equal(document.getElementById("dd-subject-help")?.textContent, "Konu 1 ile 150 karakter arasında olmalı (şu an 151).");
    fireEvent.click(byText(container, "Kaydet")!);
    assert.equal(saved.length, 1);
    unmount();
  });

  it("approval conflict shows current text (AC-6)", async () => {
    const current = makeDraft("d1", { body: "Mart başında görüşelim.", version: 2 });
    const { container, dv, out, unmount } = await panelOn("d1", "manager", "candidate");
    (out.api as unknown as Record<string, unknown>).approve = async () =>
      failure(409, "DRAFT_CHANGED", "Onaylanmadı: taslak bu arada başka bir üye tarafından değiştirildi.", [{ field: "expectedVersion", code: "DRAFT_CHANGED", message: "…", draft: current }]);
    fireEvent.click(byText(dv, "Onayla")!);
    await findByText(container, /Güncel metni okuyup yeniden onaylayın/);
    await tick();
    assert.equal((container.querySelector("#dd-body") as HTMLTextAreaElement).value, "Mart başında görüşelim.");
    assert.equal(container.querySelector("[data-testid='draft-alert']")?.getAttribute("role"), "alert");
    unmount();
  });

  it("copy only when approved (AC-7): subject and text apart, exactly the approved text", async () => {
    const draftOnly = view({ draft: makeDraft("d1") });
    assert.equal(byText(draftOnly.container, "Metni kopyala"), undefined);
    draftOnly.unmount();
    const copied: string[] = [];
    setClipboard(async (t) => { copied.push(t); });
    const { container, unmount } = view({ draft: APPROVED, brandStage: "contacted" });
    assert.equal(container.querySelector("textarea"), null);
    fireEvent.click(byText(container, "Konuyu kopyala")!);
    await tick();
    fireEvent.click(byText(container, "Metni kopyala")!);
    await tick();
    assert.deepEqual(copied, [APPROVED.subject, APPROVED.body]);
    assert.equal(container.querySelector("[data-testid='draft-status']")?.textContent, "Metin kopyalandı.");
    assert.equal(container.querySelector("[data-testid='stage-suggestion']"), null, "not Aday: no suggestion");
    assert.ok(byText(container, "Taslak olarak çoğalt"));
    unmount();
  });

  it("stage suggestion only for Aday: accepting moves the brand to İletişime geçildi", async () => {
    setClipboard(async () => {});
    const { container, dv, brands, changed, unmount } = await panelOn("d2");
    fireEvent.click(byText(dv, "Metni kopyala")!);
    const s = await findByTestId(container, "stage-suggestion");
    assert.ok(s.textContent?.includes("Lavanta Kozmetik hâlâ Aday aşamasında."));
    fireEvent.click(byText(s, "Aşamayı İletişime geçildi yap")!);
    await tick();
    assert.ok(brands.log.includes("stage b1 candidate->contacted"));
    assert.equal(changed.length, 1);
    assert.equal(container.querySelector("[data-testid='stage-suggestion']"), null);
    unmount();
  });

  it("stage conflict: someone moved the brand meanwhile, the stage stays and the current one shows", async () => {
    setClipboard(async () => {});
    const conflict = async () => failure(409, "BRAND_STAGE_CHANGED", "Aşama değişmedi.", [{ field: "stage", code: "BRAND_STAGE_CHANGED", message: "…", currentStage: "negotiating" }]);
    const { container, dv, changed, unmount } = await panelOn("d2", "editor", "candidate", conflict);
    fireEvent.click(byText(dv, "Metni kopyala")!);
    const s = await findByTestId(container, "stage-suggestion");
    fireEvent.click(byText(s, "Aşamayı İletişime geçildi yap")!);
    await findByText(container, /Güncel aşama: Görüşülüyor\./);
    assert.equal(changed.length, 0);
    unmount();
  });

  it("clipboard refused selects text and says so", async () => {
    setClipboard(async () => { throw new Error("denied"); });
    const { container, unmount } = view({ draft: APPROVED });
    fireEvent.click(byText(container, "Metni kopyala")!);
    await tick();
    assert.ok(container.querySelector("[data-testid='draft-alert']")?.textContent?.includes("Kopyalanamadı; metin seçildi"));
    assert.equal(window.getSelection()?.toString(), APPROVED.body);
    assert.equal(container.querySelector("[data-testid='stage-suggestion']"), null);
    setClipboard(null);
    unmount();
  });

  it("the delete dialog: Esc does nothing while deleting, Tab stays on the enabled button (B-037 avoided)", async () => {
    const r = view();
    fireEvent.click(byText(r.container, "Taslağı sil")!);
    await tick();
    r.rerender(React.createElement(DraftView, {
      draft: makeDraft("d1"), brandName: "Lavanta Kozmetik", brandStage: "candidate", canWrite: true, canApprove: true,
      saving: false, deleting: true, approveConflict: false, error: null, stageSaving: false, stageConflict: null,
      onSave: noop, onApprove: noop, onDuplicate: noop, onDelete: noop, onAcceptStage: noop,
    }));
    const dialog = r.container.querySelector("[role='alertdialog']")!;
    const confirm = byText(dialog, "Siliniyor…")!;
    confirm.focus();
    fireEvent.keyDown(confirm, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement, confirm);
    fireEvent.keyDown(document.body, { key: "Escape" });
    await tick();
    assert.ok(r.container.querySelector("[role='alertdialog']"));
    r.unmount();
  });
});

describe("Draft view — the proposal it was based on (spec 0019 R-12, AC-8)", () => {
  it("a proposal-based draft names the proposal's time; others carry no tag", async () => {
    const based = view({ draft: makeDraft("d1", { basedOnProposalAt: "2026-12-16T11:05:00Z" }) });
    const tag = based.container.querySelector("[data-testid='draft-proposal-tag']")!;
    assert.match(tag.textContent!, /^Öneriye dayalı · 16 Ara \d{2}:\d{2}$/);
    assert.equal(tag.querySelector("time")?.getAttribute("dateTime"), "2026-12-16T11:05:00Z");
    assert.deepEqual(await axeViolations(based.container), []);
    based.unmount();
    const plain = view();
    assert.equal(plain.container.querySelector("[data-testid='draft-proposal-tag']"), null);
    plain.unmount();
  });
});
