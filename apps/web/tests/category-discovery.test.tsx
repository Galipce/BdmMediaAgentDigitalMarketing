import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { failure, OFFLINE } from "./brands-fixtures.ts";
import { discoveryState, fakeDiscovery, foundBrand } from "./creator-fixtures.ts";
import { DISCOVERY_REASON_MESSAGES } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { CategoryDiscovery } = await import("../src/components/creator/category-discovery.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const buttons = (root: Element) => [...root.querySelectorAll("button")];
const button = (root: Element, text: string) => buttons(root).find((b) => b.textContent?.trim().startsWith(text));
const text = (root: Element) => root.textContent ?? "";
const CATS = ["Spor giyim ve tayt", "Pilates ve yoga ekipmanları"];
const RESULT = {
  generatedAt: "2026-12-17T07:20:00Z",
  generatedBy: "ayse@ornek.com",
  brands: [
    foundBrand(),
    foundBrand({ name: "Nefes Studio Wear", instagram: "nefes.studio", website: "https://nefesstudio.example", sources: ["https://nefesstudio.example"], existingBrandId: "b7" }),
    foundBrand({ name: "Kuzey Spor", instagram: null, website: "https://kuzeyspor.example", sources: ["https://kuzeyspor.example/kurumsal"] }),
  ],
};
const withResult = (extra = {}) =>
  discoveryState(CATS, { categories: [{ category: CATS[0], result: RESULT, running: false }, { category: CATS[1], result: null, running: false }], ...extra });

async function view(writer: boolean, start = discoveryState(CATS), overrides: Record<string, unknown> = {}) {
  const f = fakeDiscovery(start, overrides);
  let denied = 0;
  const opened: string[] = [];
  const added: unknown[] = [];
  const v = render(
    React.createElement(CategoryDiscovery, {
      workspaceId: "a",
      writer,
      api: f.api,
      onDenied: () => denied++,
      onOpenBrand: (id: string) => opened.push(id),
      onAddBrand: (d: unknown) => added.push(d),
    }),
  );
  const root = await findByTestId(v.container, "category-discovery");
  await tick();
  return { ...v, root, f, opened, added, denied: () => denied };
}

describe("Brand discovery by category (spec 0020)", () => {
  it("not searched: each category has Marka bul, the day's count shows (AC-1, CxdDiscoveryStates 1)", async () => {
    const { root, unmount } = await view(true);
    assert.equal(root.querySelector("h3#cd-title")?.textContent, "İş birliğine uygun marka kategorileri");
    assert.match(text(root), /Bugün kalan arama: 10 \/ 10/);
    assert.match(text(root), /Bir kategoride "Marka bul" deyin; AI web'de bu kategoride Türkiye'de satış yapan markaları kaynaklarıyla bulur\./);
    assert.equal(root.querySelectorAll("[data-testid='discovery-category']").length, 2);
    assert.ok(button(root, "Marka bul"));
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("searching is announced and blocks a second send; then the brands with their fields (AC-1, AC-10)", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((r) => (release = r));
    let calls = 0;
    const base = fakeDiscovery(discoveryState(CATS));
    const search = async (ws: string, category: string) => {
      calls++;
      await gate;
      return base.api.search(ws, category);
    };
    const { root, unmount } = await view(true, discoveryState(CATS), { search });
    fireEvent.click(button(root, "Marka bul")!);
    await tick();
    const status = root.querySelector("[role='status']")!;
    assert.equal(status.textContent, "Markalar aranıyor. Bu bir buçuk dakikaya kadar sürebilir.");
    const busy = button(root, "Aranıyor…")!;
    assert.equal(busy.getAttribute("aria-disabled"), "true");
    fireEvent.click(busy);
    assert.equal(calls, 1);
    // the other category cannot start while one runs
    assert.equal(button(root, "Marka bul"), undefined);
    release();
    await tick();
    assert.equal(status.textContent, "Spor giyim ve tayt: 2 marka bulundu.");
    const first = root.querySelector("[data-testid='discovery-category']")!;
    assert.match(text(first), /ayse@ornek\.com aradı · .+ · 2 marka/);
    assert.match(text(first), /Atlas Aktif/);
    assert.match(text(first), /@atlasaktif/);
    assert.match(text(first), /Kadınlara yönelik tayt üretiyor/);
    const links = [...first.querySelectorAll("a")];
    assert.ok(links.length >= 3);
    for (const a of links) {
      assert.equal(a.getAttribute("target"), "_blank");
      assert.equal(a.getAttribute("rel"), "noopener noreferrer");
      assert.match(a.textContent!, /\(yeni sekmede açılır\)$/);
      assert.ok(a.getAttribute("href")!.startsWith("https://"));
    }
    assert.ok(button(first, "Yeniden ara"));
    assert.match(text(root), /Bugün kalan arama: 9 \/ 10/);
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("a found brand: Marka olarak ekle hands the draft; Markalarda var goes to the brand; no Instagram is said (AC-6, AC-7)", async () => {
    const { root, added, opened, unmount } = await view(true, withResult());
    const cards = [...root.querySelectorAll("li")];
    assert.equal(cards.length, 3);
    fireEvent.click(button(cards[0], "Marka olarak ekle")!);
    assert.deepEqual(added, [{ name: "Atlas Aktif", instagram: "atlasaktif", website: "https://atlasaktif.example", category: "Spor giyim ve tayt" }]);
    assert.match(text(cards[1]), /Markalarda var/);
    assert.equal(button(cards[1], "Marka olarak ekle"), undefined);
    fireEvent.click(button(cards[1], "Markaya git")!);
    assert.deepEqual(opened, ["b7"]);
    assert.match(text(cards[2]), /Instagram adı bulunamadı/);
    fireEvent.click(button(cards[2], "Marka olarak ekle")!);
    assert.deepEqual(added[1], { name: "Kuzey Spor", instagram: "", website: "https://kuzeyspor.example", category: "Spor giyim ve tayt" });
    unmount();
  });

  it("a viewer reads the results; no search, no add (AC-8, CxdDiscoveryStates 6)", async () => {
    const { root, unmount } = await view(false, withResult());
    assert.match(text(root), /Atlas Aktif/);
    assert.equal(button(root, "Marka bul"), undefined);
    assert.equal(button(root, "Yeniden ara"), undefined);
    assert.equal(button(root, "Marka olarak ekle"), undefined);
    assert.doesNotMatch(text(root), /Bugün kalan arama/);
    assert.match(text(root), /Marka aramasını ve eklemeyi Editör ya da Yönetici yapabilir\./);
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("a model or search failure keeps the previous result, says no slot was used, offers a retry (AC-4, states 7)", async () => {
    for (const code of ["AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT"] as const) {
      const search = async () => failure(502, code, DISCOVERY_REASON_MESSAGES[code]);
      const { root, unmount } = await view(true, withResult({ remainingToday: 7 }), { search });
      fireEvent.click(button(root, "Yeniden ara")!);
      await tick();
      const alert = [...root.querySelectorAll("[role='alert']")].map((e) => e.textContent).join(" ");
      assert.match(alert, /Marka araması yapılamadı\. Günlük hakkınızdan düşülmedi\. Birazdan tekrar deneyin\./, code);
      assert.ok(button(root, "Tekrar dene"), code);
      assert.match(text(root), /Atlas Aktif/, code);
      assert.match(text(root), /Bugün kalan arama: 7 \/ 10/, code);
      unmount();
    }
  });

  it("no results: said, no slot used, search again (G-5, states 3)", async () => {
    const search = async () => failure(409, "DISCOVERY_NO_RESULTS", DISCOVERY_REASON_MESSAGES.DISCOVERY_NO_RESULTS);
    const { root, unmount } = await view(true, discoveryState(CATS), { search });
    fireEvent.click(button(root, "Marka bul")!);
    await tick();
    assert.match(text(root), /Bu kategori için kaynağıyla doğrulanan bir marka bulunamadı\. Günlük hakkınızdan düşülmedi\./);
    assert.ok(button(root, "Marka bul"));
    unmount();
  });

  it("another member searching: said, no button; the day's 10 used: the note, no button (AC-3, states 4–5)", async () => {
    const running = await view(true, discoveryState(CATS, { categories: [{ category: CATS[0], result: null, running: true }, { category: CATS[1], result: null, running: false }] }));
    const first = running.root.querySelector("[data-testid='discovery-category']")!;
    assert.match(text(first), /Bu kategoride marka araması sürüyor\. Bitince sayfayı yenileyin\./);
    assert.equal(button(first, "Marka bul"), undefined);
    running.unmount();
    const spent = await view(true, discoveryState(CATS, { remainingToday: 0 }));
    assert.match(text(spent.root), /Bugünkü 10 arama hakkı doldu\. Yarın \(Türkiye saatiyle 00:00'dan sonra\) yeniden arayabilirsiniz\./);
    assert.match(text(spent.root), /Bugün kalan arama: 0 \/ 10/);
    assert.equal(button(spent.root, "Marka bul"), undefined);
    spent.unmount();
  });

  it("a refusal for running or limit re-reads; a lost answer shows a result made after all", async () => {
    let state = discoveryState(CATS);
    const get = async () => ({ ok: true, data: state });
    const search = async () => {
      state = discoveryState(CATS, { categories: [{ category: CATS[0], result: null, running: true }, { category: CATS[1], result: null, running: false }] });
      return failure(409, "DISCOVERY_RUNNING", DISCOVERY_REASON_MESSAGES.DISCOVERY_RUNNING);
    };
    const a = await view(true, state, { get, search });
    fireEvent.click(button(a.root, "Marka bul")!);
    await tick();
    assert.match(text(a.root), /Bu kategoride marka araması sürüyor/);
    a.unmount();

    state = discoveryState(CATS);
    const madeAnyway = async () => {
      state = withResult({ remainingToday: 9 });
      return OFFLINE;
    };
    const b = await view(true, state, { get, search: madeAnyway });
    fireEvent.click(button(b.root, "Marka bul")!);
    await tick();
    await tick();
    assert.match(text(b.root), /Atlas Aktif/);
    assert.equal(b.root.querySelector("[role='status']")?.textContent, "Spor giyim ve tayt: 3 marka bulundu.");
    b.unmount();
  });

  it("a role taken away meanwhile asks the page to re-read the member", async () => {
    const search = async () => failure(404, "WORKSPACE_NOT_FOUND", "Şirket bulunamadı.");
    const { root, denied, unmount } = await view(true, discoveryState(CATS), { search });
    fireEvent.click(button(root, "Marka bul")!);
    await tick();
    assert.equal(denied(), 1);
    unmount();
  });
});
