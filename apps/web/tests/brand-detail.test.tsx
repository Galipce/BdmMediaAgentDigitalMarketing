import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { BrandEvent } from "@bdm/shared";
import { brand, failure, fakeApi, wsOf } from "./brands-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findByText, findAllByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { BrandDetail, historyLine } = await import("../src/components/brands/brand-detail.tsx");
const { BrandsPanel } = await import("../src/components/brands/brands-panel.tsx");

const noop = () => {};
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const LAVANTA = brand("b1", "Lavanta", "agreed", {
  instagram: "lavanta.co",
  website: "https://lavanta.com",
  category: "Kozmetik",
  note: "Kış kampanyası",
});
const HISTORY: BrandEvent[] = [
  { id: "e2", from: "negotiating", to: "agreed", by: "sahip@ornek.com", at: "2026-12-08T10:00:00Z" },
  { id: "e1", from: "declined", to: "negotiating", by: "ece@ornek.com", at: "2026-12-07T10:00:00Z" },
  { id: "e0", from: null, to: "declined", by: "ece@ornek.com", at: "2026-12-06T10:00:00Z" },
];

function renderDetail(props: Record<string, unknown> = {}) {
  return render(
    React.createElement(BrandDetail, {
      brand: LAVANTA,
      history: HISTORY,
      canWrite: true,
      canDelete: true,
      savingStage: false,
      stageConflict: null,
      deleting: false,
      error: null,
      onBack: noop,
      onEdit: noop,
      onStage: noop,
      onDelete: noop,
      ...props,
    }),
  );
}

describe("Brand detail (spec 0012)", () => {
  it("history newest first (AC-6): who, when, from → to; the add is the last line", async () => {
    const { container, unmount } = renderDetail();
    const lines = [...container.querySelectorAll("[data-testid='brand-history'] li")].map((li) => li.textContent ?? "");
    assert.equal(lines.length, 3);
    assert.ok(lines[0].startsWith("Görüşülüyor → Anlaşıldı"));
    assert.ok(lines[0].includes("sahip@ornek.com"));
    assert.ok(lines[1].startsWith("Olumsuz → Görüşülüyor"), "back from Olumsuz");
    assert.ok(lines[2].startsWith("Eklendi · Olumsuz"));
    assert.equal(historyLine(HISTORY[2]), "Eklendi · Olumsuz");
    // Turkey time: 10:00 UTC is 13:00 in Istanbul
    assert.ok(lines[0].includes("13:00"));
    // the stage badge carries text, not colour alone
    assert.ok(container.querySelector("[data-testid='status-pill']")?.textContent?.includes("Anlaşıldı"));
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("links open in a new tab without access to the opener (R-2)", () => {
    const { container, unmount } = renderDetail();
    const ig = container.querySelector("a[href^='https://www.instagram.com/']")!;
    assert.equal(ig.getAttribute("href"), "https://www.instagram.com/lavanta.co");
    assert.equal(ig.textContent, "@lavanta.co");
    const web = container.querySelector("a[href='https://lavanta.com']")!;
    for (const a of [ig, web]) {
      assert.equal(a.getAttribute("target"), "_blank");
      assert.equal(a.getAttribute("rel"), "noopener noreferrer");
    }
    // spec 0015 supersedes 0012/AC-2 (the e-mail line): "Bilgiler" has no e-mail; the contacts section
    // comes first and carries the addresses (brand-contacts.test.tsx)
    const info = container.querySelector("section[aria-labelledby='bd-info']")!;
    assert.ok(!info.textContent!.includes("E-posta"));
    unmount();
    const slot = renderDetail({ contactsSlot: React.createElement("section", { "data-testid": "slot" }, "kişiler") });
    const order = [...slot.container.querySelectorAll("[data-testid='slot'], section[aria-labelledby='bd-info']")];
    assert.equal(order[0].getAttribute("data-testid"), "slot");
    slot.unmount();
  });

  it("stage change sends the chosen stage; saving refuses a second send", () => {
    const sent: string[] = [];
    const { container, rerender, unmount } = renderDetail({ onStage: (s: string) => sent.push(s) });
    const select = container.querySelector("#bd-stage-select") as HTMLSelectElement;
    assert.equal(select.value, "agreed");
    assert.ok(container.querySelector("label[for='bd-stage-select']"));
    fireEvent.change(select, { target: { value: "declined" } });
    fireEvent.submit(container.querySelector("form[aria-labelledby='bd-stage']")!);
    assert.deepEqual(sent, ["declined"]);
    rerender(React.createElement(BrandDetail, { brand: LAVANTA, history: HISTORY, canWrite: true, canDelete: true, savingStage: true, stageConflict: null, deleting: false, error: null, onBack: noop, onEdit: noop, onStage: (s: string) => sent.push(s), onDelete: noop }));
    const button = container.querySelector("form[aria-labelledby='bd-stage'] button[type='submit']")!;
    assert.equal(button.getAttribute("aria-disabled"), "true");
    assert.equal(button.textContent, "Kaydediliyor…");
    fireEvent.submit(container.querySelector("form[aria-labelledby='bd-stage']")!);
    assert.deepEqual(sent, ["declined"]);
    unmount();
  });

  it("stage change through the panel writes history; the same stage adds nothing (AC-6)", async () => {
    const { api, log, history } = fakeApi([brand("b1", "Lavanta", "declined")]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api }));
    await findAllByText(container, "Lavanta");
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    const detail = await findByTestId(container, "brand-detail");
    // CI flake (PR #9): let the detail's mount effects run before choosing, or they reset the choice
    await tick();
    fireEvent.change(detail.querySelector("#bd-stage-select")!, { target: { value: "contacted" } });
    fireEvent.submit(detail.querySelector("form[aria-labelledby='bd-stage']")!);
    await findByText(container, "Olumsuz → İletişime geçildi");
    assert.ok(log.includes("stage b1 declined->contacted"));
    // same stage again: the request carries it, nothing new in the history
    fireEvent.submit(container.querySelector("form[aria-labelledby='bd-stage']")!);
    await tick();
    assert.equal(history.get("b1")!.length, 2);
    assert.equal(container.querySelectorAll("[data-testid='brand-history'] li").length, 2);
    unmount();
  });

  it("stage conflict shows current stage (AC-7)", async () => {
    const start = fakeApi([brand("b1", "Lavanta", "candidate")]);
    const { api, brands, log } = start;
    (api as unknown as Record<string, unknown>).stage = async (_w: string, id: string, to: string, expected: string) => {
      log.push(`stage ${id} ${expected}->${to}`);
      return failure(409, "BRAND_STAGE_CHANGED", "Marka bu arada başka bir üye tarafından güncellendi.", [
        { field: "expectedStage", code: "BRAND_STAGE_CHANGED", message: "…", currentStage: "negotiating" },
      ]);
    };
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api }));
    await findAllByText(container, "Lavanta");
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    const detail = await findByTestId(container, "brand-detail");
    await tick(); // as above: mount effects first (CI flake, PR #9)
    // meanwhile another member moved it on
    brands.set("b1", { ...brands.get("b1")!, stage: "negotiating" });
    fireEvent.change(detail.querySelector("#bd-stage-select")!, { target: { value: "agreed" } });
    fireEvent.submit(detail.querySelector("form[aria-labelledby='bd-stage']")!);
    await findByText(container, /Güncel aşama: Görüşülüyor\./);
    await tick();
    assert.ok(log.includes("stage b1 candidate->agreed"));
    // the page now shows the current stage and starts the choice from it
    assert.ok(container.querySelector("[data-testid='status-pill']")?.textContent?.includes("Görüşülüyor"));
    assert.equal((container.querySelector("#bd-stage-select") as HTMLSelectElement).value, "negotiating");
    assert.equal(container.querySelector("[data-testid='stage-conflict']")?.getAttribute("role"), "alert");
    unmount();
  });

  it("delete dialog (AC-8): focus on Vazgeç, Esc closes and returns focus, then a permanent delete", async () => {
    const { api, log } = fakeApi([brand("b1", "Lavanta", "candidate")]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("manager"), api }));
    await findAllByText(container, "Lavanta");
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    const detail = await findByTestId(container, "brand-detail");
    const del = byText(detail, "Markayı sil")!;
    fireEvent.click(del);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.ok(dialog);
    assert.equal(dialog.getAttribute("aria-modal"), "true");
    assert.ok(dialog.textContent?.includes("Lavanta kalıcı olarak silinsin mi?"));
    await tick();
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.equal(document.activeElement, del);
    assert.ok(!log.some((l) => l.startsWith("remove")));

    fireEvent.click(del);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Kalıcı olarak sil")!);
    await findByTestId(container, "brands-empty");
    assert.ok(log.includes("remove b1"));
    unmount();
  });

  it("the delete dialog keeps the focus: Tab cycles inside, Esc closes even with the focus outside (verify round 1 G-2)", async () => {
    const { container, unmount } = renderDetail();
    const del = byText(container, "Markayı sil")!;
    fireEvent.click(del);
    await tick();
    const dialog = container.querySelector("[role='alertdialog']")!;
    const cancel = byText(dialog, "Vazgeç")!;
    const confirm = byText(dialog, "Kalıcı olarak sil")!;
    assert.equal(document.activeElement, cancel);
    // Tab from the last button wraps to the first; Shift+Tab from the first wraps to the last
    confirm.focus();
    fireEvent.keyDown(confirm, { key: "Tab" });
    assert.equal(document.activeElement, cancel);
    fireEvent.keyDown(cancel, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement, confirm);
    // the focus escaped to the page: Tab brings it back, Esc still closes and returns it to "Markayı sil"
    (document.activeElement as HTMLElement).blur();
    assert.equal(document.activeElement, document.body);
    fireEvent.keyDown(document.body, { key: "Tab" });
    assert.equal(document.activeElement, cancel);
    (document.activeElement as HTMLElement).blur();
    fireEvent.keyDown(document.body, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.equal(document.activeElement, del);
    unmount();
  });

  it("an editor has no delete; a refused delete keeps the brand with the reason", async () => {
    const editor = renderDetail({ canDelete: false });
    assert.equal(byText(editor.container, "Markayı sil"), undefined);
    assert.ok(byText(editor.container, "Düzenle"));
    editor.unmount();

    const { api } = fakeApi([brand("b1", "Lavanta", "candidate")], {
      remove: async () => failure(500, "INTERNAL", "Beklenmeyen bir hata oluştu."),
    });
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("manager"), api }));
    await findAllByText(container, "Lavanta");
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    await findByTestId(container, "brand-detail");
    fireEvent.click(byText(container, "Markayı sil")!);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Kalıcı olarak sil")!);
    await findByText(container, "Marka silinmedi: Beklenmeyen bir hata oluştu.");
    assert.ok(container.querySelector("[data-testid='brand-detail']"));
    unmount();
  });
});

describe("Brand detail — proposal fields (spec 0019 AC-1)", () => {
  it("'Bilgiler' shows product/service, target audience and tone to every role; empty ones read as empty", () => {
    const lumen = brand("b2", "Lumen", "negotiating", {
      product: "Vegan cilt bakım serisi; serum ve nemlendirici",
      audience: "25–34 yaş, şehirde yaşayan, sade rutin arayan kadınlar",
      tone: "",
    });
    for (const canWrite of [true, false]) {
      const { container, unmount } = renderDetail({ brand: lumen, canWrite, canDelete: false });
      const info = container.querySelector("section[aria-labelledby='bd-info']")!;
      const pairs = [...info.querySelectorAll("dt")].map((dt) => [dt.textContent, dt.nextElementSibling?.textContent]);
      const byLabel = Object.fromEntries(pairs);
      assert.equal(byLabel["Ürün/hizmet"], "Vegan cilt bakım serisi; serum ve nemlendirici");
      assert.equal(byLabel["Hedef kitle"], "25–34 yaş, şehirde yaşayan, sade rutin arayan kadınlar");
      assert.equal(byLabel["Marka tonu ve değerleri"], "—"); // an empty field reads as the other empty fields
      assert.equal(Boolean(byText(container, "Düzenle")), canWrite);
      unmount();
    }
  });
});

describe("Brand page — the collaboration proposal section (spec 0019 AC-11)", () => {
  it("opened from the Creator x Marka list: the brand's page first, the proposal under 'Bilgiler'", async () => {
    const { fakeProposal, proposalOf, proposalState } = await import("./creator-fixtures.ts");
    const p = fakeProposal(proposalState({ proposal: proposalOf() }));
    const { api } = fakeApi([LAVANTA]);
    const toCreator: string[] = [];
    const v = render(
      React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api, proposals: p.api, initialBrandId: "b1", onOpenCreator: () => toCreator.push("x") }),
    );
    const detail = await findByTestId(v.container, "brand-detail");
    const card = await findByTestId(detail, "proposal-card");
    await tick();
    const info = detail.querySelector("section[aria-labelledby='bd-info']")!;
    assert.ok(info.compareDocumentPosition(card) & 4); // the proposal comes after "Bilgiler"
    assert.match(card.textContent!, /Kitlenin %46'sı/);
    assert.deepEqual(p.log, ["get"]);
    v.unmount();
  });

  it("no analysis yet: the proposal section points to the Creator x Marka tab", async () => {
    const { fakeProposal, proposalState } = await import("./creator-fixtures.ts");
    const p = fakeProposal(proposalState({ analysisGeneratedAt: null }));
    const toCreator: string[] = [];
    const v = render(
      React.createElement(BrandsPanel, { workspace: wsOf("editor"), api: fakeApi([LAVANTA]).api, proposals: p.api, initialBrandId: "b1", onOpenCreator: () => toCreator.push("x") }),
    );
    const card = await findByTestId(v.container, "proposal-card");
    await tick();
    fireEvent.click(byText(card, "Creator x Marka sekmesine git")!);
    assert.deepEqual(toCreator, ["x"]);
    v.unmount();
  });
});
