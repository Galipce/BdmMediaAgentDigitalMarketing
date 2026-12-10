import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { brand, failure, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach, makeDraft } from "./outreach-fixtures.ts";
import { APPROVED_EMAIL, NOT_LINKED, connection, fakeGmail, sendCalls, sentDraft } from "./gmail-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findAllByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

type Opts = {
  role?: "manager" | "editor" | "viewer";
  stage?: "candidate" | "contacted";
  email?: string;
  gmail?: ReturnType<typeof connection>;
  drafts?: ReturnType<typeof makeDraft>[];
  open?: string;
  answer?: (force: boolean) => unknown;
  stageOverride?: unknown;
  onOpenGmail?: () => void;
};

async function panel(o: Opts = {}) {
  const drafts = o.drafts ?? [makeDraft("d1"), APPROVED_EMAIL];
  const out = fakeOutreach(drafts);
  Object.assign(out.api as object, sendCalls(out.drafts, out.log, o.answer));
  const b = brand("b1", "Lavanta Kozmetik", o.stage ?? "candidate", { email: o.email ?? "is@lavanta.com" });
  const brands = fakeApi([b], o.stageOverride ? { stage: o.stageOverride } : {});
  const g = fakeGmail(o.gmail ?? connection());
  const v = render(
    React.createElement(OutreachPanel, {
      workspace: wsOf(o.role ?? "manager"), brand: b, onBack: noop, onBrandChanged: noop, onDenied: noop,
      api: out.api, brands: brands.api, gmail: g.api, onOpenGmail: o.onOpenGmail,
    }),
  );
  await findAllByTestId(v.container, "draft-row");
  const id = o.open ?? "d2";
  const rows = [...v.container.querySelectorAll("[data-testid='draft-row']")];
  const order = [...out.drafts.keys()].reverse();
  fireEvent.click(rows[order.indexOf(id)]);
  await findByTestId(v.container, "draft-view");
  await tick();
  return { ...v, out, brands, g };
}

describe("Send section (spec 0014)", () => {
  it("confirm shows from, to, subject; cancel sends nothing; Esc closes and the focus returns (AC-4, AC-11)", async () => {
    const { container, out, unmount } = await panel();
    const section = container.querySelector("[data-testid='send-section']")!;
    assert.match(section.textContent!, /Gönderenthedidivibe <thedidivibe@gmail\.com>/);
    assert.match(section.textContent!, /Alıcıis@lavanta\.com/);
    const open = byText(container, "Gmail ile gönder")!;
    fireEvent.click(open);
    const dialog = container.querySelector("[role='dialog']")!;
    assert.equal(dialog.getAttribute("aria-modal"), "true");
    assert.match(dialog.textContent!, /Bu e-posta gönderilsin mi\?/);
    assert.match(dialog.textContent!, /Gönderenthedidivibe <thedidivibe@gmail\.com>/);
    assert.match(dialog.textContent!, /Alıcıis@lavanta\.com/);
    assert.match(dialog.textContent!, /KonuYaz koleksiyonu için iş birliği/);
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    // the focus wraps inside the dialog (jsdom does not move it on Tab by itself)
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement?.textContent, "Gönder");
    fireEvent.keyDown(document, { key: "Tab" });
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.keyDown(document, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='dialog']"), null);
    assert.equal(document.activeElement, open);
    fireEvent.click(open);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Vazgeç")!);
    await tick();
    assert.equal(out.log.filter((l) => l.startsWith("send")).length, 0);
    unmount();
  });

  it("sends; Gönderildi with sender, time, recipient; announced; stage suggestion only for Aday (AC-4, AC-8)", async () => {
    const { container, out, brands, unmount } = await panel();
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    assert.deepEqual(out.log.filter((l) => l.startsWith("send")), ["send d2"]);
    const view = container.querySelector("[data-testid='draft-view']")!;
    assert.match(view.textContent!, /Durum: Gönderildi/);
    assert.match(container.querySelector("[data-testid='draft-sent-line']")!.textContent!, /Gönderen ayse@ornek\.com · 10 Ara 2026 14:32 · Alıcı is@lavanta\.com/);
    assert.equal(container.querySelector("[data-testid='send-status']")!.textContent, "E-posta gönderildi.");
    assert.equal(byText(container, "Gmail ile gönder"), undefined);
    assert.match(container.textContent!, /Gönderilmiş taslak tekrar gönderilemez ve silinemez/);
    const suggestion = container.querySelector("[data-testid='stage-suggestion']")!;
    assert.match(suggestion.textContent!, /Lavanta Kozmetik hâlâ Aday aşamasında\./);
    assert.match(suggestion.textContent!, /Aşama kendiliğinden değişmez/);
    fireEvent.click(byText(suggestion, "Aşamayı İletişime geçildi yap")!);
    await tick();
    assert.ok(brands.log.some((l: string) => l.startsWith("stage")));
    const chip = container.querySelectorAll("[data-testid='draft-row']")[0];
    assert.match(chip.textContent!, /Gönderildi/);
    unmount();

    const contacted = await panel({ stage: "contacted" });
    fireEvent.click(byText(contacted.container, "Gmail ile gönder")!);
    fireEvent.click(byText(contacted.container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    assert.equal(contacted.container.querySelector("[data-testid='stage-suggestion']"), null);
    contacted.unmount();
  });

  it("stage conflict after the send (0012 R-9)", async () => {
    const { container, unmount } = await panel({
      stageOverride: async () => failure(409, "BRAND_STAGE_CHANGED", "Aşama değişti.", [{ field: "expectedStage", currentStage: "negotiating" }]),
    });
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    fireEvent.click(byText(container, "Aşamayı İletişime geçildi yap")!);
    await tick();
    assert.match(container.querySelector("[data-testid='stage-suggestion']")!.textContent!, /Aşama değişmedi: .*Görüşülüyor/);
    unmount();
  });

  it("sending blocks a second send and is announced (AC-6, AC-11)", async () => {
    let release: (v: unknown) => void = noop;
    const pending = new Promise((r) => (release = r));
    const { container, out, unmount } = await panel({ answer: () => pending });
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    assert.equal(container.querySelector("[data-testid='send-status']")!.textContent, "E-posta gönderiliyor. Bu birkaç saniye sürebilir.");
    const busy = [...container.querySelectorAll("button")].filter((b) => b.textContent === "Gönderiliyor…");
    assert.ok(busy.length >= 1);
    for (const b of busy) {
      assert.equal(b.getAttribute("aria-disabled"), "true");
      fireEvent.click(b);
    }
    assert.equal(out.log.filter((l) => l.startsWith("send")).length, 1);
    await act(async () => release({ ok: true, data: { draft: sentDraft(APPROVED_EMAIL) } }));
    await tick();
    assert.equal(out.log.filter((l) => l.startsWith("send")).length, 1);
    unmount();
  });

  it("a known failure keeps it approved and offers Tekrar dene (AC-7)", async () => {
    let calls = 0;
    const { container, out, unmount } = await panel({
      answer: () => (calls++ === 0 ? failure(502, "GMAIL_REJECTED", "Gönderilemedi: Gmail e-postayı kabul etmedi. Taslak onaylı kaldı; hiçbir şey gönderilmedi.") : undefined),
    });
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    const alert = container.querySelector("[data-testid='send-alert']")!;
    assert.match(alert.textContent!, /Gönderilemedi\./);
    assert.match(alert.textContent!, /hiçbir şey gönderilmedi/);
    assert.match(container.querySelector("[data-testid='draft-view']")!.textContent!, /Durum: Onaylandı/);
    fireEvent.click(byText(alert, "Tekrar dene")!);
    await tick();
    assert.deepEqual(out.log.filter((l) => l.startsWith("send")), ["send d2", "send d2"]);
    assert.match(container.querySelector("[data-testid='draft-view']")!.textContent!, /Durum: Gönderildi/);
    unmount();
  });

  it("unknown: the Sent-folder note; mark as sent, or send again behind its own confirmation (AC-7a)", async () => {
    const unknown = { ...APPROVED_EMAIL, sendState: "unknown" as const };
    const { container, out, unmount } = await panel({ drafts: [makeDraft("d1"), unknown] });
    const alert = container.querySelector("[data-testid='send-alert']")!;
    assert.match(alert.textContent!, /Gönderim sonucu bilinmiyor\./);
    assert.match(alert.textContent!, /Gmail'in Gönderilenler klasörünü kontrol edin/);
    assert.match(container.querySelector("[data-testid='draft-view']")!.textContent!, /Durum: Sonuç bilinmiyor/);
    assert.match(container.querySelectorAll("[data-testid='draft-row']")[0].textContent!, /Sonuç bilinmiyor/);
    assert.equal(byText(container, "Gmail ile gönder"), undefined);
    fireEvent.click(byText(container, "Yine de gönder")!);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.match(dialog.textContent!, /Lavanta Kozmetik bu e-postayı iki kez alabilir/);
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(byText(dialog, "Vazgeç")!);
    await tick();
    assert.equal(out.log.filter((l) => l.startsWith("send")).length, 0);
    fireEvent.click(byText(container, "Yine de gönder")!);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Yine de gönder")!);
    await tick();
    assert.deepEqual(out.log.filter((l) => l.startsWith("send")), ["send d2 force"]);
    unmount();

    const mark = await panel({ drafts: [makeDraft("d1"), unknown] });
    fireEvent.click(byText(mark.container, "Gönderildi olarak işaretle")!);
    await tick();
    assert.deepEqual(mark.out.log.filter((l) => l.startsWith("markSent") || l.startsWith("send")), ["markSent d2"]);
    assert.match(mark.container.querySelector("[data-testid='draft-sent-line']")!.textContent!, /Gönderildi olarak işaretleyen sahip@ornek\.com .* elle işaretlendi/);
    assert.match(mark.container.textContent!, /Panel yeniden göndermedi/);
    mark.unmount();

    const editor = await panel({ role: "editor", drafts: [makeDraft("d1"), unknown] });
    assert.equal(byText(editor.container, "Yine de gönder"), undefined);
    assert.equal(byText(editor.container, "Gönderildi olarak işaretle"), undefined);
    editor.unmount();
  });

  it("no control for blocked states and roles (AC-5)", async () => {
    for (const role of ["editor", "viewer"] as const) {
      const { container, unmount } = await panel({ role });
      assert.equal(byText(container, "Gmail ile gönder"), undefined, role);
      if (role === "editor") assert.match(container.querySelector("[data-testid='send-section']")!.textContent!, /Gönderimi bu şirketin Yöneticisi yapar/);
      unmount();
    }
    const opened: string[] = [];
    const nl = await panel({ gmail: NOT_LINKED, onOpenGmail: () => opened.push("gmail") });
    assert.match(nl.container.textContent!, /Gmail bağlı değil\./);
    assert.equal(byText(nl.container, "Gmail ile gönder"), undefined);
    fireEvent.click(byText(nl.container, "Gmail bağlantısına git")!);
    assert.deepEqual(opened, ["gmail"]);
    nl.unmount();
    const broken = await panel({ gmail: connection({ status: "broken" }), onOpenGmail: noop });
    assert.match(broken.container.querySelector("[data-testid='send-alert']")!.textContent!, /Gmail bağlantısı koptu; Yönetici yeniden bağlamalı\./);
    assert.ok(byText(broken.container, "Yeniden bağla"));
    assert.equal(byText(broken.container, "Gmail ile gönder"), undefined);
    broken.unmount();
    const noEmail = await panel({ email: "" });
    assert.match(noEmail.container.textContent!, /Markanın e-postası kayıtlı değil\./);
    assert.equal(byText(noEmail.container, "Gmail ile gönder"), undefined);
    noEmail.unmount();
    const dm = makeDraft("d3", { channel: "dm", subject: "", status: "approved", approvedBy: "sahip@ornek.com", approvedAt: "2026-12-09T08:42:00Z" });
    const dmPanel = await panel({ drafts: [makeDraft("d1"), dm], open: "d3" });
    assert.equal(dmPanel.container.querySelector("[data-testid='send-section']"), null);
    dmPanel.unmount();
    const raw = await panel({ open: "d1" });
    assert.equal(raw.container.querySelector("[data-testid='send-section']"), null);
    raw.unmount();
  });

  it("a send that finds the link broken shows it at once (AC-3)", async () => {
    const { container, g, unmount } = await panel({
      answer: () => failure(409, "GMAIL_BROKEN", "Gmail bağlantısı koptu; Yönetici yeniden bağlamalı."),
    });
    g.set(connection({ status: "broken" }));
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    assert.match(container.querySelector("[data-testid='send-alert']")!.textContent!, /Gmail bağlantısı koptu; Yönetici yeniden bağlamalı\./);
    assert.equal(byText(container, "Gmail ile gönder"), undefined);
    unmount();
  });

  it("the send area stays empty-handed until the connection is read", async () => {
    const out = fakeOutreach([makeDraft("d1"), APPROVED_EMAIL]);
    Object.assign(out.api as object, sendCalls(out.drafts, out.log));
    const b = brand("b1", "Lavanta Kozmetik", "candidate", { email: "is@lavanta.com" });
    const g = fakeGmail(connection(), { get: async () => failure(0, "OFFLINE", "Sunucuya ulaşılamıyor.") });
    const v = render(React.createElement(OutreachPanel, { workspace: wsOf("manager"), brand: b, onBack: noop, onBrandChanged: noop, onDenied: noop, api: out.api, brands: fakeApi([b]).api, gmail: g.api }));
    await findAllByTestId(v.container, "draft-row");
    fireEvent.click(v.container.querySelectorAll("[data-testid='draft-row']")[0]);
    await findByTestId(v.container, "draft-view");
    await tick();
    assert.match(v.container.querySelector("[data-testid='send-gmail-pending']")!.textContent!, /okunamadı/);
    assert.equal(byText(v.container, "Gmail ile gönder"), undefined);
    v.unmount();
  });
});

describe("Send section — review round 1 fixes (spec 0014)", () => {
  it("L-4: the unknown note does not claim a timeout", async () => {
    const unknown = { ...APPROVED_EMAIL, sendState: "unknown" as const };
    const { container, unmount } = await panel({ drafts: [makeDraft("d1"), unknown] });
    const alert = container.querySelector("[data-testid='send-alert']")!.textContent!;
    assert.match(alert, /Gmail'den kesin bir cevap alınamadı; e-posta gitmiş olabilir/);
    assert.doesNotMatch(alert, /30 saniye/);
    unmount();
  });

  it("L-5: after the send the focus is on the section, not lost", async () => {
    const { container, unmount } = await panel();
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    await tick();
    assert.equal(document.activeElement?.id, "sg-title");
    unmount();
  });

  it("L-6: a server failure while recording shows unknown, never a plain failure", async () => {
    const { container, out, unmount } = await panel({
      answer: () => {
        out.drafts.set("d2", { ...APPROVED_EMAIL, sendState: "unknown" });
        return failure(500, "INTERNAL_ERROR", "Gönderim sonucu bilinmiyor; e-posta gitmiş olabilir. Gmail'in Gönderilenler klasörünü kontrol edin.");
      },
    });
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    const alert = container.querySelector("[data-testid='send-alert']")!.textContent!;
    assert.doesNotMatch(alert, /Gönderilemedi\./);
    assert.match(alert, /Gönderim sonucu bilinmiyor\./);
    assert.ok(byText(container, "Gönderildi olarak işaretle"));
    unmount();
  });

  it("I-4: an editor sees that Gmail is not linked, without the manager's link", async () => {
    const { container, unmount } = await panel({ role: "editor", gmail: NOT_LINKED, onOpenGmail: noop });
    assert.match(container.textContent!, /Gmail bağlı değil\./);
    assert.match(container.textContent!, /Gmail'i bu şirketin Yöneticisi bağlar\./);
    assert.equal(byText(container, "Gmail bağlantısına git"), undefined);
    assert.doesNotMatch(container.querySelector("[data-testid='send-section']")!.textContent!, /Gönderimi bu şirketin Yöneticisi yapar/);
    unmount();
  });
});

describe("Send section — review round 2 fixes (spec 0014)", () => {
  it("Low-1: a server failure that left the draft untouched is shown as Gönderilemedi", async () => {
    const { container, unmount } = await panel({
      answer: () => failure(500, "INTERNAL_ERROR", "Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin."),
    });
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    fireEvent.click(byText(container.querySelector("[role='dialog']")!, "Gönder")!);
    await tick();
    const alert = container.querySelector("[data-testid='send-alert']")!.textContent!;
    assert.match(alert, /Gönderilemedi./);
    assert.match(alert, /Beklenmeyen bir hata oluştu/);
    assert.doesNotMatch(alert, /Gönderim sonucu bilinmiyor/);
    unmount();
  });

  it("Info-4: the list row shows who sent it and when, without the recipient", async () => {
    const sent = sentDraft(APPROVED_EMAIL);
    const { container, unmount } = await panel({ drafts: [makeDraft("d1"), sent] });
    const row = container.querySelectorAll("[data-testid='draft-row']")[0].textContent!;
    assert.match(row, /Gönderen ayse@ornek.com · 10 Ara 2026 14:32/);
    assert.doesNotMatch(row, /Alıcı/);
    unmount();
  });
});
