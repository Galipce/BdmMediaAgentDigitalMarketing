import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { ContentItem } from "@bdm/shared";
import { contentItem, fakeContent, CHANNELS } from "./content-fixtures.ts";
import { KAHVALTI, GOZLEME, fakeMedia, wsOf } from "./media-fixtures.ts";

/* Spec 0023 slice 2a (design `Share`): the manager's approval window shows exactly what goes out; an
   editor waits for approval; per-channel cards with the live link, retry and "Paylaşıldı say"; a
   publishing channel is moved forward while the screen is open (AC-6…AC-8, AC-12). */

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { ContentEditor } = await import("../src/components/content/content-editor.tsx");

const tick = (ms = 20) => act(async () => { await new Promise((r) => setTimeout(r, ms)); });
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const READY = contentItem("c1", { caption: "Sabahın en güzel sesi", hashtags: ["#menemen"], channels: ["ig"], version: 4 });

async function screen(role: "manager" | "editor" | "viewer", item: ContentItem, fake = fakeContent([item])) {
  const m = fakeMedia([KAHVALTI, GOZLEME]);
  const v = render(
    React.createElement(ContentEditor, {
      workspace: wsOf(role), item, media: [KAHVALTI, GOZLEME], channels: CHANNELS, api: fake.api, media_api: m.api,
      onBack: () => undefined, onSaved: () => undefined, onDeleted: () => undefined, pollMs: 30,
    }),
  );
  await findByTestId(v.container, "content-editor");
  return { ...v, f: fake };
}

describe("İçerik paylaşımı (spec 0023 slice 2a)", () => {
  it("the manager's approval window shows the exact final text; Esc closes it (AC-6, AC-12)", async () => {
    const { container, f, unmount } = await screen("manager", READY);
    fireEvent.click(button(container, "Paylaş…")!);
    const dialog = await findByTestId(container, "share-dialog");
    assert.equal(dialog.getAttribute("aria-modal"), "true");
    assert.equal(container.querySelector("[data-testid='share-text']")!.textContent, "Sabahın en güzel sesi\n\n#menemen");
    assert.match(dialog.textContent!, /Instagram @bademkahvaltievi/);
    assert.match(dialog.textContent!, /kahvalti-tabagi\.jpg/);
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.keyDown(dialog, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[data-testid='share-dialog']"), null);
    assert.ok(!f.log.some((l) => l.startsWith("share")));
    unmount();
  });

  it("confirming shares the shown version; the channel card shows the live link (AC-6, AC-7)", async () => {
    const { container, f, unmount } = await screen("manager", READY);
    fireEvent.click(button(container, "Paylaş…")!);
    fireEvent.click(button(await findByTestId(container, "share-dialog"), "Onayla ve paylaş")!);
    await tick();
    assert.ok(f.log.includes("share c1 v4"));
    const card = container.querySelector("[data-testid='pub-ig']")!;
    assert.match(card.textContent!, /Instagram.*Paylaşıldı/);
    assert.equal(card.querySelector("a")!.getAttribute("rel"), "noopener noreferrer");
    assert.equal(container.querySelector("[data-testid='ce-live']")!.textContent, "Paylaşıldı.");
    assert.equal((container.querySelector("#ce-caption") as HTMLTextAreaElement).readOnly, true); // approved: unchanged
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("an editor sees no Paylaş, only 'Yönetici onayı bekliyor' (AC-6)", async () => {
    const { container, unmount } = await screen("editor", READY);
    assert.equal(button(container, "Paylaş…"), undefined);
    assert.match(container.textContent!, /Yönetici onayı bekliyor/);
    unmount();
  });

  it("unsaved changes must be saved before sharing (H-1)", async () => {
    const { container, unmount } = await screen("manager", READY);
    fireEvent.change(container.querySelector("#ce-caption")!, { target: { value: "değişti" } });
    await tick();
    assert.equal(button(container, "Paylaş…")!.disabled, true);
    unmount();
  });

  it("a changed draft is refused with an alert and reloaded (H-1)", async () => {
    const fake = fakeContent([{ ...READY, version: 5 }]);
    const { container, unmount } = await screen("manager", READY, fake);
    fireEvent.click(button(container, "Paylaş…")!);
    fireEvent.click(button(await findByTestId(container, "share-dialog"), "Onayla ve paylaş")!);
    await tick();
    assert.match(container.querySelector("[data-testid='ce-alert'] [role='alert']")!.textContent!, /İçerik siz bakarken değişti/);
    unmount();
  });

  it("a publishing channel moves forward while the screen is open (ADR 0015 madde 3)", async () => {
    const fake = fakeContent([READY]);
    fake.state.share = "publishing";
    const { container, f, unmount } = await screen("manager", READY, fake);
    fireEvent.click(button(container, "Paylaş…")!);
    fireEvent.click(button(await findByTestId(container, "share-dialog"), "Onayla ve paylaş")!);
    await tick();
    assert.match(container.querySelector("[data-testid='pub-ig']")!.textContent!, /Paylaşılıyor/);
    await tick(80);
    assert.ok(f.log.includes("advance c1"));
    assert.match(container.querySelector("[data-testid='pub-ig']")!.textContent!, /Paylaşıldı/);
    assert.equal(container.querySelector("[data-testid='ce-live']")!.textContent, "Paylaşım tamamlandı.");
    unmount();
  });

  it("unknown: retry only after the check, or 'Paylaşıldı say' (AC-8)", async () => {
    const unknown = contentItem("c1", {
      ...READY, status: "approved",
      publications: [{ channel: "ig", state: "unknown", permalink: null, reason: "no_answer" }],
    });
    const { container, f, unmount } = await screen("manager", unknown);
    const card = container.querySelector("[data-testid='pub-ig']")!;
    assert.match(card.textContent!, /Sonuç bilinmiyor.*Meta zamanında cevap vermedi/);
    assert.equal(button(card, "Yeniden dene")!.disabled, true);
    fireEvent.click(card.querySelector("input[type='checkbox']")!);
    await tick();
    assert.equal(button(card, "Yeniden dene")!.disabled, false);
    fireEvent.click(button(card, "Paylaşıldı say")!);
    await tick();
    assert.ok(f.log.includes("mark c1 ig"));
    unmount();
  });

  it("failed: the manager retries; a viewer only reads (AC-8)", async () => {
    const failed = contentItem("c1", {
      ...READY, status: "approved",
      publications: [{ channel: "ig", state: "failed", permalink: null, reason: "meta_rejected" }],
    });
    const m = await screen("manager", failed);
    fireEvent.click(button(m.container.querySelector("[data-testid='pub-ig']")!, "Yeniden dene")!);
    await tick();
    assert.ok(m.f.log.includes("retry c1 ig false"));
    m.unmount();
    const v = await screen("viewer", failed);
    assert.equal(button(v.container.querySelector("[data-testid='pub-ig']")!, "Yeniden dene"), undefined);
    assert.match(v.container.textContent!, /Meta içeriği kabul etmedi/);
    v.unmount();
  });
it("after sharing, focus moves to the heading; the window is an alertdialog described by its warning (L-3)", async () => {
    const { container, unmount } = await screen("manager", READY);
    fireEvent.click(button(container, "Paylaş…")!);
    const dialog = await findByTestId(container, "share-dialog");
    assert.equal(dialog.getAttribute("role"), "alertdialog");
    assert.match(document.getElementById(dialog.getAttribute("aria-describedby")!)!.textContent!, /hemen yayımlanır/);
    fireEvent.click(button(dialog, "Onayla ve paylaş")!);
    await tick();
    assert.equal(document.activeElement?.id, "ce-title");
    unmount();
  });

  it("an approved item whose every channel failed can be deleted by the manager only (L-2, R-11)", async () => {
    const failed = contentItem("c1", {
      ...READY, status: "approved", deletable: true,
      publications: [{ channel: "ig", state: "failed", permalink: null, reason: "meta_rejected" }],
    });
    const m = await screen("manager", failed);
    fireEvent.click(button(m.container, "Sil")!);
    await tick();
    assert.ok(m.f.log.includes("remove c1"));
    m.unmount();
    const e = await screen("editor", failed);
    assert.equal(button(e.container, "Sil"), undefined);
    e.unmount();
    const published = contentItem("c1", { ...READY, status: "approved", deletable: false,
      publications: [{ channel: "ig", state: "published", permalink: "https://www.instagram.com/p/A/", reason: null }] });
    const p = await screen("manager", published);
    assert.equal(button(p.container, "Sil"), undefined);
    p.unmount();
  });
});

