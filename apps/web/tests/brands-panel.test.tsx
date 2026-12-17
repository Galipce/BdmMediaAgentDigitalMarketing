import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { OFFLINE, brand, contact, fakeApi, wsOf } from "./brands-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findByText, findAllByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { BrandsPanel } = await import("../src/components/brands/brands-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const buttons = (root: Element) => [...root.querySelectorAll("button")];
const byText = (root: Element, text: string) => buttons(root).find((b) => b.textContent?.trim() === text);
const rowNames = (root: Element) =>
  [...root.querySelectorAll("[data-testid='brand-row'] th button span:first-child")].map((s) => s.textContent);

describe("Brands panel (spec 0012)", () => {
  it("added brand shows in list (AC-2): name only, stage defaults to Aday, first history line", async () => {
    const { api, log } = fakeApi([]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api }));
    // loading, then the empty list with its first-brand button
    assert.ok(container.querySelector("[data-testid='brands-loading']"));
    await findByTestId(container, "brands-empty");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(byText(container, "İlk markayı ekle")!);

    const form = await findByTestId(container, "brand-form");
    fireEvent.change(form.querySelector("#bf-name")!, { target: { value: "  Lavanta  " } });
    fireEvent.submit(form.querySelector("form")!);
    const detail = await findByTestId(container, "brand-detail");
    assert.equal(log.find((l) => l.startsWith("create")), 'create {"name":"Lavanta","stage":"candidate"}');
    assert.equal(detail.querySelector("h2")?.textContent, "Lavanta");
    const first = detail.querySelector("[data-testid='brand-history'] li");
    assert.ok(first?.textContent?.includes("Eklendi · Aday"));
    assert.ok(first?.textContent?.includes("ece@ornek.com"));

    fireEvent.click(byText(detail, "‹ Markalara dön")!);
    await findByTestId(container, "brands-panel");
    await tick();
    assert.deepEqual(rowNames(container), ["Lavanta"]);
    unmount();
  });

  it("all fields and a chosen start stage reach the server", async () => {
    const { api, log } = fakeApi([]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("manager"), api }));
    await findByTestId(container, "brands-empty");
    fireEvent.click(byText(container, "Marka ekle")!);
    const form = await findByTestId(container, "brand-form");
    const set = (id: string, value: string) => fireEvent.change(form.querySelector(id)!, { target: { value } });
    set("#bf-name", "Lavanta");
    set("#bf-instagram", "@lavanta.co");
    set("#bf-category", "Kozmetik");
    set("#bf-email", "isbirligi@lavanta.com");
    set("#bf-website", "https://lavanta.com");
    set("#bf-stage", "contacted");
    set("#bf-note", "Kış kampanyası");
    fireEvent.submit(form.querySelector("form")!);
    await findByTestId(container, "brand-detail");
    const sent = JSON.parse(log.find((l) => l.startsWith("create"))!.slice("create ".length));
    assert.deepEqual(sent, {
      name: "Lavanta",
      instagram: "@lavanta.co",
      email: "isbirligi@lavanta.com",
      website: "https://lavanta.com",
      category: "Kozmetik",
      note: "Kış kampanyası",
      stage: "contacted",
    });
    unmount();
  });

  it("stage filter counts and Turkish search (AC-10)", async () => {
    const { api } = fakeApi([
      brand("b1", "İPEK Kozmetik", "negotiating", { instagram: "ipek.kozmetik", updatedAt: "2026-12-08T10:00:00Z" }),
      brand("b2", "Işık Kahve", "candidate", { instagram: "isikkahve" }),
      brand("b3", "Lavanta", "candidate", { instagram: "lavanta.co" }),
      brand("b4", "Deniz", "declined"),
    ]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api }));
    await findAllByText(container, "Lavanta");
    assert.deepEqual(await axeViolations(container), []);

    // every chip carries its count from the full list; the pressed state is announced
    const chip = (label: string) => buttons(container.querySelector("[role='group']")!).find((b) => b.firstChild?.textContent === label)!;
    assert.equal(chip("Tümü").getAttribute("aria-pressed"), "true");
    assert.equal(chip("Tümü").lastChild?.textContent, "4");
    assert.equal(chip("Aday").lastChild?.textContent, "2");
    assert.equal(chip("Görüşülüyor").lastChild?.textContent, "1");
    assert.equal(chip("Anlaşıldı").lastChild?.textContent, "0");
    assert.equal(chip("Olumsuz").lastChild?.textContent, "1");

    fireEvent.click(chip("Aday"));
    assert.equal(chip("Aday").getAttribute("aria-pressed"), "true");
    assert.equal(chip("Tümü").getAttribute("aria-pressed"), "false");
    assert.deepEqual(rowNames(container).sort(), ["Işık Kahve", "Lavanta"]);
    assert.equal(container.querySelector("[data-testid='brands-result']")?.textContent, "4 markadan 2 tanesi gösteriliyor");
    // counts do not shrink with the filter
    assert.equal(chip("Görüşülüyor").lastChild?.textContent, "1");

    fireEvent.click(chip("Tümü"));
    const search = container.querySelector("#br-search")!;
    // Turkish case: "ipek" finds "İPEK", "ışık" finds "Işık"; the handle is searched too
    fireEvent.change(search, { target: { value: "ipek" } });
    assert.deepEqual(rowNames(container), ["İPEK Kozmetik"]);
    fireEvent.change(search, { target: { value: "ışık" } });
    assert.deepEqual(rowNames(container), ["Işık Kahve"]);
    fireEvent.change(search, { target: { value: "@LAVANTA.CO" } });
    assert.deepEqual(rowNames(container), ["Lavanta"]);

    // no match: the explanation and "Filtreleri temizle"
    fireEvent.change(search, { target: { value: "zzz" } });
    const none = container.querySelector("[data-testid='brands-no-match']")!;
    assert.ok(none.textContent?.includes('"zzz" araması hiçbir markayla eşleşmedi.'));
    fireEvent.click(byText(none, "Filtreleri temizle")!);
    assert.equal(rowNames(container).length, 4);
    assert.equal((search as HTMLInputElement).value, "");
    unmount();
  });

  it("search folds every form of i: ikea finds IKEA, ISIK finds the isik handle (review round 1 M-1)", async () => {
    const { api } = fakeApi([
      brand("b1", "IKEA", "candidate"),
      brand("b2", "Kahve Evi", "candidate", { instagram: "isikkahve" }),
      brand("b3", "Lavanta", "candidate"),
    ]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api }));
    await findAllByText(container, "Lavanta");
    const search = container.querySelector("#br-search")!;
    fireEvent.change(search, { target: { value: "ikea" } });
    assert.deepEqual(rowNames(container), ["IKEA"]);
    fireEvent.change(search, { target: { value: "ISIK" } });
    assert.deepEqual(rowNames(container), ["Kahve Evi"]);
    unmount();
  });

  it("the list keeps the server's order, newest change first (R-8)", async () => {
    const { api } = fakeApi([
      brand("b2", "Yeni", "candidate", { updatedAt: "2026-12-08T12:00:00Z" }),
      brand("b1", "Eski", "candidate", { updatedAt: "2026-12-01T12:00:00Z" }),
    ]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api }));
    await findAllByText(container, "Eski");
    assert.deepEqual(rowNames(container), ["Yeni", "Eski"]);
    // the phone cards come from the same rows
    const cards = container.querySelector("ul.bdm-brand-cards")!;
    assert.equal(cards.querySelectorAll("li").length, 2);
    unmount();
  });

  it("viewer sees no controls (AC-9)", async () => {
    const empty = fakeApi([]);
    const first = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api: empty.api }));
    const box = await findByTestId(first.container, "brands-empty");
    assert.equal(box.querySelector("button"), null);
    assert.ok(box.textContent?.includes("Markaları bu şirketteki Editör ve Yöneticiler ekler."));
    first.unmount();

    // spec 0015 (plan A-2): the address is the brand's contact now (0012/AC-2 → CB-1)
    const { api, log } = fakeApi([brand("b1", "Lavanta", "agreed", { note: "not" })], {}, { b1: [contact("c1", "a@lavanta.com", true, "Ayşe")] });
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api }));
    await findAllByText(container, "Lavanta");
    assert.equal(byText(container, "Marka ekle"), undefined);
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    const detail = await findByTestId(container, "brand-detail");
    for (const control of ["Düzenle", "Markayı sil", "Aşamayı kaydet", "+ Kişi ekle", "Birincil yap", "Sil"]) assert.equal(byText(detail, control), undefined, control);
    assert.equal(detail.querySelector("#bd-stage-select"), null);
    // the viewer still reads the brand, its contacts and its history
    assert.ok(detail.querySelector("[data-testid='brand-contacts']")?.textContent?.includes("a@lavanta.com"));
    assert.ok(detail.querySelector("[data-testid='brand-history'] li"));
    assert.deepEqual(await axeViolations(container), []);
    assert.ok(!log.some((l) => /^(create|edit|stage|remove)/.test(l)));
    unmount();
  });

  it("an editor edits without a stage field; no delete for an editor", async () => {
    const { api, log } = fakeApi([brand("b1", "Lavanta", "agreed", { category: "Kozmetik" })]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api }));
    await findAllByText(container, "Lavanta");
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    const detail = await findByTestId(container, "brand-detail");
    assert.equal(byText(detail, "Markayı sil"), undefined);
    fireEvent.click(byText(detail, "Düzenle")!);
    const form = await findByTestId(container, "brand-form");
    assert.equal(form.querySelector("#bf-stage"), null);
    assert.equal((form.querySelector("#bf-category") as HTMLInputElement).value, "Kozmetik");
    fireEvent.change(form.querySelector("#bf-category")!, { target: { value: "" } });
    fireEvent.submit(form.querySelector("form")!);
    await findByTestId(container, "brand-detail");
    const sent = JSON.parse(log.find((l) => l.startsWith("edit"))!.slice("edit b1 ".length));
    assert.equal("stage" in sent, false);
    assert.equal(sent.category, "");
    unmount();
  });

  it("offline list: the error with Tekrar dene reloads", async () => {
    let down = true;
    const { api, log } = fakeApi([brand("b1", "Lavanta", "candidate")]);
    const realList = (api as unknown as { list: () => Promise<unknown> }).list;
    (api as unknown as { list: () => Promise<unknown> }).list = async () => (down ? (log.push("list"), OFFLINE) : realList());
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api }));
    await findByText(container, "Markalar yüklenemedi.");
    assert.ok(container.textContent?.includes("Sunucuya ulaşılamıyor"));
    down = false;
    fireEvent.click(byText(container, "Tekrar dene")!);
    await findAllByText(container, "Lavanta");
    unmount();
  });

  it("a brand gone meanwhile shows Marka bulunamadı (AC-8)", async () => {
    const { api, brands } = fakeApi([brand("b1", "Lavanta", "candidate")]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("manager"), api }));
    await findAllByText(container, "Lavanta");
    brands.delete("b1");
    fireEvent.click(container.querySelector("[data-testid='brand-row'] th button")!);
    const gone = await findByTestId(container, "brand-gone");
    assert.ok(gone.textContent?.includes("Marka bulunamadı"));
    fireEvent.click(byText(gone, "Markalara dön")!);
    await findByTestId(container, "brands-empty");
    unmount();
  });
});

describe("Brands panel — a brand from discovery (spec 0020)", () => {
  const DRAFT = { name: "Atlas Aktif", instagram: "atlasaktif", website: "https://atlasaktif.example", category: "Spor giyim ve tayt" };

  it("the add form opens filled in with the note; saving creates the brand and opens its page (AC-7, R-10)", async () => {
    const { api, log } = fakeApi([]);
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api, initialDraft: DRAFT }));
    const form = await findByTestId(container, "brand-form");
    assert.equal(form.querySelector("[data-testid='brand-form-notice']")?.textContent, "Bilgiler marka keşfinden geldi (Spor giyim ve tayt). Kaydetmeden önce kontrol edin.");
    const value = (id: string) => (form.querySelector(id) as HTMLInputElement).value;
    assert.equal(value("#bf-name"), "Atlas Aktif");
    assert.equal(value("#bf-instagram"), "atlasaktif");
    assert.equal(value("#bf-website"), "https://atlasaktif.example");
    assert.equal(value("#bf-category"), "Spor giyim ve tayt");
    assert.equal(value("#bf-note"), ""); // "neden uygun" never goes to the note (G-2)
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.submit(form.querySelector("form")!);
    await findByTestId(container, "brand-detail");
    const created = JSON.parse(log.find((l) => l.startsWith("create"))!.slice("create ".length));
    assert.deepEqual(created, { name: "Atlas Aktif", instagram: "atlasaktif", website: "https://atlasaktif.example", category: "Spor giyim ve tayt", stage: "candidate" });
    unmount();
  });

  it("cancelling creates nothing; a viewer never gets the form", async () => {
    const { api, log } = fakeApi([]);
    const editor = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api, initialDraft: DRAFT }));
    const form = await findByTestId(editor.container, "brand-form");
    fireEvent.click(byText(form, "Vazgeç")!);
    await findByTestId(editor.container, "brands-empty");
    assert.equal(log.find((l) => l.startsWith("create")), undefined);
    // "Marka ekle" afterwards starts empty
    fireEvent.click(byText(editor.container, "İlk markayı ekle")!);
    const again = await findByTestId(editor.container, "brand-form");
    assert.equal((again.querySelector("#bf-name") as HTMLInputElement).value, "");
    assert.equal(again.querySelector("[data-testid='brand-form-notice']"), null);
    editor.unmount();
    const viewer = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api, initialDraft: DRAFT }));
    await findByTestId(viewer.container, "brands-empty");
    assert.equal(viewer.container.querySelector("[data-testid='brand-form']"), null);
    viewer.unmount();
  });
});

