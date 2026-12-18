import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { failure } from "./brands-fixtures.ts";
import { AI_ANSWER, contentItem, fakeContent } from "./content-fixtures.ts";
import { GOZLEME, KAHVALTI, BAHCE, fakeMedia, wsOf } from "./media-fixtures.ts";

/* Spec 0023 slice 1 (designs `Main`, `Editor`, `States`): the İçerik list, the draft editor with the AI
   preparation and the brand voice — roles, kind ↔ media, channels with reasons, overwrite confirmation,
   announcements, keyboard and the automatic accessibility check (AC-1…AC-4, AC-10, AC-12). */

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { ContentPanel } = await import("../src/components/content/content-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const live = (c: Element) => {
  const el = c.querySelector("[data-testid='ce-live']")!;
  assert.equal(el.getAttribute("role"), "status");
  return el.textContent ?? "";
};

async function screen(role: "manager" | "editor" | "viewer" = "editor", items = [] as ReturnType<typeof contentItem>[], overrides: Record<string, unknown> = {}) {
  const f = fakeContent(items, overrides);
  const m = fakeMedia([KAHVALTI, GOZLEME, BAHCE]);
  const pictures: string[] = [];
  const v = render(
    React.createElement(ContentPanel, {
      workspace: wsOf(role),
      api: f.api,
      media_api: m.api,
      picture: async (url: string) => {
        pictures.push(url);
        return "SlBFRw==";
      },
    }),
  );
  await findByTestId(v.container, "content-panel");
  await tick();
  return { ...v, f, m, pictures };
}

describe("İçerik (spec 0023 slice 1)", () => {
  it("empty list; a viewer cannot start a draft but reads the brand voice (AC-10, AC-1)", async () => {
    const { container, unmount } = await screen("viewer");
    assert.match(container.querySelector("[data-testid='content-empty']")!.textContent!, /Henüz içerik yok/);
    assert.equal(button(container, "+ Yeni içerik"), undefined);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("rows show kind, text, channel states (AC-10)", async () => {
    const shared = contentItem("c2", {
      kind: "carousel", caption: "Gözlemenin her türlüsü", channels: ["ig", "fb"], status: "approved",
      publications: [{ channel: "ig", state: "published", permalink: null, reason: null }, { channel: "fb", state: "failed", permalink: null, reason: "x" }],
    });
    const { container, unmount } = await screen("editor", [contentItem("c1", { caption: "" }), shared]);
    const rows = [...container.querySelectorAll("[data-testid='content-row']")].map((r) => r.textContent ?? "");
    assert.match(rows[0]!, /Gönderi.*Taslak — AI henüz hazırlamadı.*Instagram.*Taslak/);
    assert.match(rows[1]!, /Carousel.*Gözlemenin her türlüsü.*Instagram.*Paylaşıldı.*Facebook.*Başarısız/);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("new draft: kind ↔ media hint, channel without permission disabled with its reason, save (AC-2, AC-9)", async () => {
    const { container, f, unmount } = await screen("editor");
    fireEvent.click(button(container, "+ Yeni içerik")!);
    await findByTestId(container, "content-editor");
    fireEvent.click([...container.querySelectorAll("[role='radio']")].find((r) => r.textContent?.startsWith("Reels"))!);
    const boxes = [...container.querySelectorAll("[data-testid='media-picker'] input[type='checkbox']")] as HTMLInputElement[];
    fireEvent.click(boxes[0]!); // a picture for a reels
    await tick();
    assert.match(container.querySelector("[data-testid='ce-kind-hint']")!.textContent!, /Reels 1 video alır/);
    fireEvent.click(boxes[0]!);
    fireEvent.click(boxes[1]!); // the video
    await tick();
    assert.equal(container.querySelector("[data-testid='ce-kind-hint']"), null);
    const fb = [...container.querySelectorAll("fieldset input[type='checkbox']")].find((i) => i.getAttribute("aria-describedby") === "ce-ch-fb") as HTMLInputElement;
    assert.equal(fb.disabled, true);
    assert.match(container.querySelector("[data-testid='ce-ch-fb']")!.textContent!, /Facebook sayfasına paylaşım için yeniden bağlayın/);
    const ig = [...container.querySelectorAll("fieldset input[type='checkbox']")].find((i) => !i.hasAttribute("aria-describedby") && i.closest("label")?.textContent?.includes("Instagram")) as HTMLInputElement;
    fireEvent.click(ig);
    fireEvent.click(button(container, "Kaydet")!);
    await tick();
    assert.ok(f.log.includes("create reels m2 ig"));
    assert.match(live(container), /Taslak kaydedildi/);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("AI ile hazırla: pictures from the media, caption and tags filled, announced (AC-3)", async () => {
    const { container, f, pictures, unmount } = await screen("editor", [contentItem("c1", { channels: ["ig"] })]);
    fireEvent.click(button(container, "Aç")!);
    await findByTestId(container, "content-editor");
    fireEvent.click(button(container, "AI ile hazırla")!);
    await tick();
    await tick();
    assert.ok(f.log.includes("prepare c1 1 false"));
    assert.equal(pictures.length, 1);
    assert.equal((container.querySelector("#ce-caption") as HTMLTextAreaElement).value, AI_ANSWER.caption);
    assert.equal((container.querySelector("#ce-tags") as HTMLInputElement).value, "#menemen #kahvaltı #haftasonu");
    assert.match(live(container), /AI taslağı hazırladı\. Bugün 29 hak kaldı\./);
    unmount();
  });

  it("after a hand edit the AI asks before overwriting (AC-4)", async () => {
    const { container, f, unmount } = await screen("editor", [contentItem("c1", { caption: "Elle", captionEdited: true })]);
    fireEvent.click(button(container, "Aç")!);
    await findByTestId(container, "content-editor");
    fireEvent.click(button(container, "AI ile hazırla")!);
    await tick();
    await tick();
    const dialog = container.querySelector("[data-testid='ce-overwrite']")!;
    assert.equal(dialog.getAttribute("role"), "alertdialog");
    assert.equal((container.querySelector("#ce-caption") as HTMLTextAreaElement).value, "Elle");
    fireEvent.click(button(dialog, "Yine de hazırla")!);
    await tick();
    await tick();
    assert.ok(f.log.includes("prepare c1 1 true"));
    assert.equal((container.querySelector("#ce-caption") as HTMLTextAreaElement).value, AI_ANSWER.caption);
    unmount();
  });

  it("an AI failure is an alert; the draft stays (AC-5)", async () => {
    const { container, unmount } = await screen("editor", [contentItem("c1")], {
      prepare: async () => failure(429, "CONTENT_AI_DAILY_LIMIT", "Bugünkü 30 AI hazırlığı kullanıldı. Yarın yenilenir; metni elle yazabilirsiniz."),
    });
    fireEvent.click(button(container, "Aç")!);
    await findByTestId(container, "content-editor");
    fireEvent.click(button(container, "AI ile hazırla")!);
    await tick();
    await tick();
    const alertEl = container.querySelector("[data-testid='ce-alert'] [role='alert']")!;
    assert.match(alertEl.textContent!, /Bugünkü 30 AI hazırlığı kullanıldı/);
    assert.equal((container.querySelector("#ce-caption") as HTMLTextAreaElement).value, "");
    unmount();
  });

  it("carousel order changes by keyboard buttons (AC-4, AC-12)", async () => {
    const { container, f, unmount } = await screen("editor", [contentItem("c1", { kind: "carousel", mediaIds: ["m1", "m2", "m3"] })]);
    fireEvent.click(button(container, "Aç")!);
    await findByTestId(container, "content-editor");
    const down = container.querySelector("button[aria-label='kahvalti-tabagi.jpg: aşağı taşı']") as HTMLButtonElement;
    down.focus();
    fireEvent.click(down);
    await tick();
    const order = [...container.querySelectorAll("ol[aria-label='Seçilen medya (sıralı)'] li")].map((li) => li.textContent ?? "");
    assert.match(order[0]!, /gozleme-hazirlik\.mp4/);
    assert.match(order[1]!, /kahvalti-tabagi\.jpg/);
    fireEvent.click(button(container, "Kaydet")!);
    await tick();
    assert.ok(f.log.includes("update c1"));
    unmount();
  });

  it("a viewer opens a draft read-only: no save, no AI", async () => {
    const { container, unmount } = await screen("viewer", [contentItem("c1", { caption: "Metin" })]);
    fireEvent.click(button(container, "Aç")!);
    await findByTestId(container, "content-editor");
    assert.equal(button(container, "Kaydet"), undefined);
    assert.equal(button(container, "AI ile hazırla"), undefined);
    assert.equal((container.querySelector("#ce-caption") as HTMLTextAreaElement).readOnly, true);
    unmount();
  });

  it("brand voice: the manager edits and saves, announced (AC-1)", async () => {
    const { container, f, unmount } = await screen("manager");
    fireEvent.click(button(container, "Marka sesi")!);
    await findByTestId(container, "brand-voice");
    await tick();
    fireEvent.change(container.querySelector("#bv-tone")!, { target: { value: "Samimi, sıcak" } });
    fireEvent.click(button(container, "+ Örnek ekle")!);
    fireEvent.change(container.querySelector("textarea[aria-label='Örnek gönderi 1']")!, { target: { value: "Pazar sabahı serpme kahvaltı" } });
    fireEvent.click(button(container, "Kaydet")!);
    await tick();
    assert.ok(f.log.includes("saveVoice Samimi, sıcak"));
    const status = container.querySelector("[data-testid='bv-live']")!;
    assert.equal(status.getAttribute("role"), "status");
    assert.match(status.textContent!, /Marka sesi kaydedildi/);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("brand voice: an editor reads it, cannot edit (AC-1)", async () => {
    const f = fakeContent();
    f.setVoice({ tone: "Samimi", avoid: "Fiyat", examples: [], canEdit: false });
    const m = fakeMedia([]);
    const v = render(React.createElement(ContentPanel, { workspace: wsOf("editor"), api: f.api, media_api: m.api }));
    await findByTestId(v.container, "content-panel");
    fireEvent.click(button(v.container, "Marka sesi")!);
    await findByTestId(v.container, "brand-voice");
    await tick();
    assert.equal((v.container.querySelector("#bv-tone") as HTMLTextAreaElement).readOnly, true);
    assert.equal(button(v.container, "Kaydet"), undefined);
    assert.match(v.container.textContent!, /Yalnızca Yönetici düzenler/);
    v.unmount();
  });
});
