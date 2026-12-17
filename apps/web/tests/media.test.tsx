import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { MediaItem, Workspace } from "@bdm/shared";
import { OFFLINE } from "./brands-fixtures.ts";
import { BAHCE, GB, GOZLEME, KAHVALTI, failure, fakeMedia, file, wsOf } from "./media-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { MediaPanel } = await import("../src/components/media/media-panel.tsx");
const { MediaDetail } = await import("../src/components/media/media-detail.tsx");

const tick = (ms = 20) => act(async () => { await new Promise((r) => setTimeout(r, ms)); });
const byText = (root: Element, text: string) =>
  [...root.querySelectorAll("button, a")].find((b) => b.textContent?.trim() === text) as HTMLElement | undefined;
const names = (root: Element) => [...root.querySelectorAll("[data-testid='media-grid'] li a")].map((a) => a.textContent);

async function mount(ws: Workspace, start: MediaItem[], overrides: Record<string, unknown> = {}, used?: number) {
  const fake = fakeMedia(start, overrides, used);
  const denied: string[] = [];
  const view = render(React.createElement(MediaPanel, { workspace: ws, api: fake.api, onDenied: () => denied.push("denied") }));
  await tick();
  return { ...view, ...fake, denied };
}

function choose(root: Element, files: File[]) {
  const input = root.querySelector("#media-file") as HTMLInputElement;
  Object.defineProperty(input, "files", { value: files, configurable: true });
  fireEvent.change(input);
}

describe("Media library (spec 0017)", () => {
  it("lists newest first with previews, video length and the space used (AC-1)", async () => {
    const { container, unmount, log } = await mount(wsOf("viewer"), [GOZLEME, KAHVALTI, BAHCE], {}, Math.round(3.2 * GB));
    assert.deepEqual(log, ["list"]);
    assert.deepEqual(names(container), ["gozleme-hazirlik.mp4", "kahvalti-tabagi.jpg", "bahce-masalar.webp"]);
    assert.equal(container.querySelector("[data-testid='media-usage']")?.textContent, "3,2 / 20 GB");
    assert.ok(container.querySelector("[role='img'][aria-label=\"20 GB'ın 3,2 GB'ı kullanıldı\"]"));
    assert.equal(container.querySelector("[data-testid='media-count']")?.textContent, "3 dosya");
    const img = container.querySelector("img") as HTMLImageElement;
    assert.equal(img.getAttribute("alt"), "kahvalti-tabagi.jpg"); // the preview's text is the file name
    assert.equal(img.getAttribute("src"), "https://store.test/get/m1?inline=1");
    const cards = [...container.querySelectorAll("[data-testid='media-grid'] li")].map((li) => li.textContent ?? "");
    assert.ok(cards[0].includes("0:42") && cards[0].includes("MP4 · 84 MB · reels"), cards[0]);
    assert.ok(cards[1].includes("JPG · 2,4 MB · menü, yaz"), cards[1]);
    assert.ok(cards[2].includes("WebP · 1,1 MB · mekan"), cards[2]);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("upload, progress, listed: the file button, progress announced, Yüklendi, back on the list (AC-1, AC-6)", async () => {
    let release: (v: "done") => void = () => {};
    let progress: (p: number) => void = () => {};
    const { container, unmount, log } = await mount(wsOf("editor"), [], {
      put: (_u: string, _h: unknown, _f: Blob, onProgress: (p: number) => void) => {
        log.push("put");
        progress = onProgress;
        return new Promise((r) => (release = r));
      },
    });
    assert.match(container.textContent!, /Henüz dosya yok/);
    assert.match(container.textContent!, /Görsel en fazla 20 MB, video en fazla 500 MB\./);
    fireEvent.click(byText(container, "İlk dosyayı yükle")!);
    await tick();
    assert.match(container.textContent!, /Dosya yükle/);
    assert.equal(document.activeElement?.id, "upload-title"); // VERIFY r1 UI-2: the keyboard follows the screen
    assert.equal(container.querySelector("[data-testid='upload-limits']")?.textContent,
      "JPG, PNG, WebP en fazla 20 MB · MP4, MOV en fazla 500 MB · kalan alan 20,0 GB");
    // the keyboard path: a real button opens the file chooser; the input itself is out of the tab order
    const button = byText(container, "Dosya seç") as HTMLButtonElement;
    assert.equal(button.tagName, "BUTTON");
    let clicked = false;
    (container.querySelector("#media-file") as HTMLInputElement).addEventListener("click", () => (clicked = true));
    button.click();
    assert.ok(clicked);
    assert.equal(container.querySelector("#media-file")?.getAttribute("tabindex"), "-1");
    choose(container, [file("kahvalti-tabagi.jpg", "image/jpeg", Math.round(2.4 * 1024 * 1024))]);
    await tick();
    await act(async () => progress(62));
    const bar = container.querySelector("[role='progressbar']")!;
    assert.equal(bar.getAttribute("aria-valuenow"), "62");
    assert.equal(bar.getAttribute("aria-label"), "kahvalti-tabagi.jpg yükleniyor");
    assert.equal(container.querySelector("li [role='status']")?.textContent, "Yükleniyor… %62");
    assert.deepEqual(await axeViolations(container), []);
    await act(async () => release("done"));
    await tick();
    assert.deepEqual(log.slice(1), [
      `start kahvalti-tabagi.jpg image/jpeg ${Math.round(2.4 * 1024 * 1024)}`,
      "put",
      "complete u100",
      "list",
    ]);
    const done = container.querySelector("li [role='status']");
    assert.equal(done?.textContent, "kahvalti-tabagi.jpg Yüklendi");
    assert.match(container.querySelector("[data-testid='upload-limits']")!.textContent!, /kalan alan 20,0 GB/);
    fireEvent.click(byText(container, "‹ Medyaya dön")!);
    await tick();
    assert.deepEqual(names(container), ["kahvalti-tabagi.jpg"]);
    assert.equal(document.activeElement?.id, "media-title");
    unmount();
  });

  it("rejections: type, size, full space, content mismatch; a lost connection is tried again (AC-2)", async () => {
    let puts = 0;
    const { container, unmount, log } = await mount(wsOf("manager"), [KAHVALTI], {
      put: async (_u: string, _h: unknown, _f: Blob, onProgress: (p: number) => void) => {
        puts += 1;
        onProgress(10);
        return puts === 2 ? "network" : "done";
      },
      complete: async (_ws: string, id: string) => {
        log.push(`complete ${id}`);
        return id === "u100"
          ? failure(422, "MEDIA_TYPE_MISMATCH", "Dosyanın içeriği uzantısıyla uyuşmuyor.")
          : { ok: true, data: { item: { ...KAHVALTI, id, name: "bahce-masalar.webp" } } };
      },
    }, 20 * GB - 1000);
    fireEvent.click(byText(container, "Yükle")!);
    await tick();
    assert.match(container.querySelector("[data-testid='upload-limits']")!.textContent!, /kalan alan 1 KB/);
    choose(container, [
      file("menu.pdf", "application/pdf"),
      file("tanitim-uzun.mov", "video/quicktime", Math.round(1.2 * GB)),
      file("buyuk.png", "image/png", 21 * 1024 * 1024),
      file("sigmaz.jpg", "image/jpeg", 2000),
      file("gorsel.png", "image/png", 500),
      file("bahce-masalar.webp", "image/webp", 400),
    ]);
    await tick(60);
    const alerts = [...container.querySelectorAll("ul > li > [role='alert']")].map((li) => li.textContent);
    assert.deepEqual(alerts, [
      "menu.pdf — yüklenmediBu dosya türü desteklenmiyor. Görsel (JPG, PNG, WebP) ya da video (MP4, MOV) yükleyin.",
      "tanitim-uzun.mov — yüklenmediVideo en fazla 500 MB olabilir (bu dosya 1,2 GB).",
      "buyuk.png — yüklenmediGörsel en fazla 20 MB olabilir (bu dosya 21 MB).",
      "sigmaz.jpg — yüklenmediŞirketin 20 GB alanı doldu; yeni dosya için önce dosya silin.",
      "gorsel.png — yüklenmediDosyanın içeriği uzantısıyla uyuşmuyor.",
      "bahce-masalar.webp — yüklenmediBağlantı koptu.Tekrar dene",
    ]);
    assert.equal(container.querySelectorAll("li[role]").length, 0); // VERIFY r1 UI-1: a list item stays a list item
    assert.deepEqual(await axeViolations(container), []);
    // the screen's checks sent nothing for the first four
    assert.deepEqual(log.filter((l) => l.startsWith("start")), ["start gorsel.png image/png 500", "start bahce-masalar.webp image/webp 400"]);
    fireEvent.click(container.querySelector("button[aria-label='Tekrar dene: bahce-masalar.webp']")!);
    await tick(60);
    assert.equal(container.querySelectorAll("ul > li > [role='alert']").length, 5);
    assert.ok([...container.querySelectorAll("li [role='status']")].some((s) => s.textContent === "bahce-masalar.webp Yüklendi"));
    // review F-3: only the upload whose PUT was lost is given back; a rejected one the server already removed
    assert.deepEqual(log.filter((l) => l.startsWith("remove")), ["remove u101"]);
    unmount();
  });

  it("search by name and tag with Turkish letters, type filter, no match and clearing (AC-3)", async () => {
    const isik = { ...BAHCE, id: "m4", name: "IŞIK-gece.png", mime: "image/png" as const, tags: [] };
    const { container, unmount } = await mount(wsOf("viewer"), [GOZLEME, KAHVALTI, BAHCE, isik]);
    const q = container.querySelector("#media-q") as HTMLInputElement;
    assert.ok(container.querySelector("label[for='media-q']"));
    fireEvent.change(q, { target: { value: "MENÜ" } });
    assert.deepEqual(names(container), ["kahvalti-tabagi.jpg"]); // a tag
    fireEvent.change(q, { target: { value: "ışık" } });
    assert.deepEqual(names(container), ["IŞIK-gece.png"]);
    fireEvent.change(q, { target: { value: "" } });
    const filter = (label: string) => [...container.querySelectorAll("[role='group'] button")].find((b) => b.textContent === label)!;
    fireEvent.click(filter("Video"));
    assert.equal(filter("Video").getAttribute("aria-pressed"), "true");
    assert.equal(filter("Tümü").getAttribute("aria-pressed"), "false");
    assert.deepEqual(names(container), ["gozleme-hazirlik.mp4"]);
    fireEvent.change(q, { target: { value: "kampanya" } });
    assert.match(container.textContent!, /Bu aramayla eşleşen dosya yok/);
    assert.match(container.textContent!, /"kampanya" araması Video türünde hiçbir dosyayla eşleşmedi\./);
    assert.equal(container.querySelector("[data-testid='media-count']")?.textContent, "0 dosya");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(byText(container, "Filtreleri temizle")!);
    await tick();
    assert.equal(names(container).length, 4);
    assert.equal(q.value, "");
    assert.equal(document.activeElement, container.querySelector("#media-q")); // VERIFY r1 UI-2
    unmount();
  });

  it("detail: name and tag rules on screen and from the server; saved (AC-3)", async () => {
    const { container, unmount, log } = await mount(wsOf("editor"), [KAHVALTI]);
    fireEvent.click(byText(container, "kahvalti-tabagi.jpg")!);
    await tick();
    assert.equal(document.activeElement?.id, "media-detail-title"); // VERIFY r1 UI-2
    assert.equal(container.querySelector("[data-testid='media-facts']")?.textContent,
      "JPG · 2,4 MB · 1920×1440 · yükleyen mert@ornek.com · 11 Ara 2026 10:12");
    const img = container.querySelector("img")!;
    assert.equal(img.getAttribute("src"), "https://store.test/get/m1?inline=1");
    assert.equal(img.getAttribute("alt"), "kahvalti-tabagi.jpg");
    const tags = container.querySelector("#md-tags") as HTMLInputElement;
    assert.equal(tags.value, "menü, yaz");
    fireEvent.change(tags, { target: { value: "menü, yaz, kahvaltı, kampanya, aralık, yeni" } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    assert.equal(container.querySelector("#md-tags-err")?.textContent, "En fazla 5 etiket olabilir (şu an 6). Her etiket en fazla 30 karakter.");
    assert.equal(tags.getAttribute("aria-invalid"), "true");
    assert.equal(tags.getAttribute("aria-describedby"), "md-tags-err");
    const name = container.querySelector("#md-name") as HTMLInputElement;
    fireEvent.change(name, { target: { value: "a".repeat(121) } });
    fireEvent.change(tags, { target: { value: "menü, Menü, kış" } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    assert.equal(container.querySelector("#md-name-err")?.textContent, "Dosya adı en fazla 120 karakter olabilir (şu an 121).");
    assert.ok(!log.some((l) => l.startsWith("edit")));
    fireEvent.change(name, { target: { value: " Kahvaltı tabağı.jpg " } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    assert.ok(log.includes(`edit m1 ${JSON.stringify({ name: "Kahvaltı tabağı.jpg", tags: ["menü", "kış"] })}`));
    assert.equal(container.querySelector("[role='status']")?.textContent, "Kaydedildi.");
    assert.equal(tags.value, "menü, kış");
    unmount();
    // the server's field messages show under their field
    const second = await mount(wsOf("editor"), [KAHVALTI], {
      edit: async () => failure(422, "VALIDATION_FAILED", "Girilen bilgiler geçersiz.", [
        { field: "name", code: "MEDIA_NAME_EMPTY", message: "Dosya adı boş olamaz." },
      ]),
    });
    fireEvent.click(byText(second.container, "kahvalti-tabagi.jpg")!);
    await tick();
    fireEvent.submit(second.container.querySelector("form")!);
    await tick();
    assert.equal(second.container.querySelector("#md-name-err")?.textContent, "Dosya adı boş olamaz.");
    second.unmount();
  });

  it("viewer has no controls: no upload, no form, no delete; downloads (AC-4)", async () => {
    const empty = await mount(wsOf("viewer"), []);
    assert.match(empty.container.textContent!, /Dosyaları bu şirketin Editörleri ve Yöneticileri yükler\./);
    assert.equal(empty.container.querySelectorAll("button").length, 0);
    empty.unmount();
    const { container, unmount } = await mount(wsOf("viewer"), [GOZLEME]);
    assert.equal(byText(container, "Yükle"), undefined);
    fireEvent.click(byText(container, "gozleme-hazirlik.mp4")!);
    await tick();
    assert.equal(container.querySelector("form"), null);
    assert.equal(byText(container, "Sil"), undefined);
    const video = container.querySelector("video")!;
    assert.ok(video.hasAttribute("controls")); // the browser's own player
    assert.equal(video.getAttribute("src"), "https://store.test/get/m2?inline=1");
    assert.equal(video.getAttribute("aria-label"), "Video oynatıcı: gozleme-hazirlik.mp4");
    assert.equal(container.querySelector("[data-testid='media-facts']")?.textContent,
      "MP4 · 84 MB · 0:42 · yükleyen ayse@ornek.com · 11 Ara 2026 10:12 · etiketler: reels");
    assert.equal((byText(container, "İndir") as HTMLAnchorElement).getAttribute("href"), "https://store.test/get/m2?inline=0");
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("only a manager deletes, after a confirmation; keyboard: focus, Tab cycle, Esc (AC-4, AC-6)", async () => {
    const ed = await mount(wsOf("editor"), [KAHVALTI]);
    fireEvent.click(byText(ed.container, "kahvalti-tabagi.jpg")!);
    await tick();
    assert.equal(byText(ed.container, "Sil"), undefined);
    ed.unmount();
    const { container, unmount, log } = await mount(wsOf("manager"), [KAHVALTI, BAHCE]);
    fireEvent.click(byText(container, "kahvalti-tabagi.jpg")!);
    await tick();
    const sil = byText(container, "Sil")!;
    fireEvent.click(sil);
    await tick();
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.equal(dialog.getAttribute("aria-modal"), "true");
    assert.equal(container.querySelector("#mdx-title")?.textContent, "kahvalti-tabagi.jpg silinsin mi?");
    assert.equal(container.querySelector("#mdx-desc")?.textContent, "Dosya ve kaydı kalıcı olarak silinir; çöp kutusu yoktur. Bu işlem geri alınamaz.");
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    (byText(container, "Dosyayı sil") as HTMLElement).focus();
    fireEvent.keyDown(document, { key: "Tab" });
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement?.textContent, "Dosyayı sil");
    fireEvent.keyDown(document, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.equal(document.activeElement, sil);
    assert.ok(!log.some((l) => l.startsWith("remove")));
    fireEvent.click(sil);
    await tick();
    fireEvent.click(byText(container, "Dosyayı sil")!);
    await tick();
    assert.ok(log.includes("remove m1"));
    assert.equal(container.querySelector("p[role='status']")?.textContent, "kahvalti-tabagi.jpg silindi.");
    assert.deepEqual(names(container), ["bahce-masalar.webp"]);
    assert.equal(document.activeElement?.id, "media-title"); // VERIFY r1 UI-2
    unmount();
  });

  it("list error with Tekrar dene; a removed role re-reads the member; a gone file (AC-6)", async () => {
    let fail = true;
    const fake = fakeMedia([KAHVALTI]);
    const real = fake.api.list;
    const api = { ...fake.api, list: async (ws: string) => (fail ? OFFLINE : real(ws)) };
    const broken = render(React.createElement(MediaPanel, { workspace: wsOf("editor"), api }));
    await tick();
    const alert = broken.container.querySelector("[role='alert']")!;
    assert.match(alert.textContent!, /^Medya yüklenemedi. Sunucuya ulaşılamıyor./);
    assert.deepEqual(await axeViolations(broken.container), []);
    fail = false;
    fireEvent.click(byText(broken.container, "Tekrar dene")!);
    await tick();
    assert.deepEqual(names(broken.container), ["kahvalti-tabagi.jpg"]);
    broken.unmount();
    const denied = await mount(wsOf("editor"), [], { list: async () => failure(404, "WORKSPACE_NOT_FOUND", "Şirket bulunamadı.") });
    assert.deepEqual(denied.denied, ["denied"]);
    denied.unmount();
    const gone = await mount(wsOf("viewer"), [KAHVALTI], { links: async () => failure(404, "MEDIA_NOT_FOUND", "Dosya bulunamadı.") });
    fireEvent.click(byText(gone.container, "kahvalti-tabagi.jpg")!);
    await tick();
    assert.match(gone.container.querySelector("[role='alert']")!.textContent!, /Dosya bulunamadı\./);
    assert.equal(document.activeElement?.textContent?.trim(), "‹ Medyaya dön"); // VERIFY r1 UI-2
    gone.unmount();
  });

  it("an open file that drops out of the list moves the keyboard to the way back (review r5 F-2)", async () => {
    const fake = fakeMedia([KAHVALTI]);
    const props = { workspaceId: "w1", canWrite: true, canDelete: true, api: fake.api, onBack: () => {}, onChanged: () => {}, onDeleted: () => {} };
    const v = render(React.createElement(MediaDetail, { ...props, item: KAHVALTI }));
    await tick();
    assert.equal(document.activeElement?.id, "media-detail-title");
    v.rerender(React.createElement(MediaDetail, { ...props, item: null }));
    await tick();
    assert.equal(document.activeElement?.textContent?.trim(), "‹ Medyaya dön");
    v.unmount();
  });

  it("phone width: the grid becomes two columns, the header stacks (AC-6)", async () => {
    const { container, unmount } = await mount(wsOf("editor"), [KAHVALTI, GOZLEME]);
    const css = container.querySelector("style")?.textContent ?? "";
    assert.match(css, /\.bdm-media-grid\{display:grid;grid-template-columns:repeat\(3,minmax\(0,1fr\)\)/);
    assert.match(css, /@media \(max-width: 640px\)\{\.bdm-media-grid\{grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/);
    assert.ok(container.querySelector("ul.bdm-media-grid"));
    // every touch target is at least 44 px
    for (const b of container.querySelectorAll("button")) {
      assert.ok(parseInt((b as HTMLElement).style.minHeight, 10) >= 44, b.textContent ?? "");
    }
    unmount();
  });
});
