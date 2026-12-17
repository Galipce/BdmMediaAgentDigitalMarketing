import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { failure } from "./brands-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { DraftForm } = await import("../src/components/outreach/draft-form.tsx");
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");
const { fakeOutreach } = await import("./outreach-fixtures.ts");
const { brand, fakeApi, wsOf } = await import("./brands-fixtures.ts");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const alertText = (root: Element) => root.querySelector("[data-testid='draft-form-alert']")?.textContent ?? "";

function form(props: Record<string, unknown> = {}) {
  const sent: unknown[] = [];
  const view = render(React.createElement(DraftForm, { submitting: false, failure: null, limitReached: false, companyDescriptionEmpty: false, onSubmit: (i: unknown) => sent.push(i), onCancel: noop, ...props }));
  return { ...view, sent };
}

async function panel(overrides: Record<string, unknown> = {}, opts = {}) {
  const out = fakeOutreach([], opts, overrides);
  const view = render(React.createElement(OutreachPanel, { workspace: wsOf("editor"), brand: brand("b1", "Lavanta Kozmetik", "candidate"), onBack: noop, onBrandChanged: noop, onDenied: noop, api: out.api, brands: fakeApi([]).api }));
  await findByTestId(view.container, "outreach-empty");
  fireEvent.click(byText(view.container, "İlk taslağı oluştur")!);
  await findByTestId(view.container, "draft-form");
  return { ...view, out };
}

describe("Draft form (spec 0013)", () => {
  it("generates and opens the draft (AC-2): channel, language, instruction; Turkish by default", async () => {
    const { container, out, unmount } = await panel();
    const f = container.querySelector("[data-testid='draft-form']")!;
    assert.equal(document.activeElement, f.querySelector("#df-title"));
    for (const id of ["df-note"]) assert.ok(f.querySelector(`label[for='${id}']`));
    assert.deepEqual([...f.querySelectorAll("legend")].map((l) => l.textContent), ["Kanal", "Dil"]);
    assert.ok(f.textContent?.includes("Markanın e-postası ve notu gönderilmez."));
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.submit(f);
    const view = await findByTestId(container, "draft-view");
    assert.equal(out.log.find((l) => l.startsWith("generate")), 'generate {"channel":"email","language":"tr"}');
    assert.equal(view.querySelector("h2")?.textContent, "E-posta taslağı · Türkçe");
    assert.equal((view.querySelector("#dd-subject") as HTMLInputElement).value, "Yaz koleksiyonu için iş birliği");

    fireEvent.click(byText(container, "Taslak oluştur")!);
    const f2 = await findByTestId(container, "draft-form");
    fireEvent.click(f2.querySelectorAll("input[name='df-channel']")[1]);
    fireEvent.click(f2.querySelectorAll("input[name='df-lang']")[1]);
    fireEvent.change(f2.querySelector("#df-note")!, { target: { value: "  Kısa tut.  " } });
    fireEvent.submit(f2);
    const dm = await findByTestId(container, "draft-view");
    await tick();
    assert.equal(out.log.filter((l) => l.startsWith("generate"))[1], 'generate {"channel":"dm","language":"en","instruction":"Kısa tut."}');
    assert.equal(dm.querySelector("#dd-subject"), null);
    unmount();
  });

  it("instruction over 500: the summary, the field message, focus on the field; nothing sent", () => {
    const { container, sent, unmount } = form();
    fireEvent.change(container.querySelector("#df-note")!, { target: { value: "a".repeat(501) } });
    fireEvent.submit(container.querySelector("form")!);
    assert.equal(sent.length, 0);
    assert.ok(alertText(container).includes("Taslak oluşturulmadı: 1 alanı düzeltin."));
    const note = container.querySelector("#df-note")!;
    assert.equal(note.getAttribute("aria-invalid"), "true");
    assert.equal(document.getElementById("df-note-help")?.textContent, "Ek talimat en fazla 500 karakter olmalı (şu an 501).");
    assert.equal(document.activeElement, note);
    unmount();
  });

  it("empty company description warns; a manager gets the settings link (G-4)", () => {
    let opened = 0;
    const m = form({ companyDescriptionEmpty: true, onOpenSettings: () => opened++ });
    assert.ok(m.container.textContent?.includes("Şirket açıklaması boş; taslak genel kalır."));
    fireEvent.click(byText(m.container, "Ayarlar › Şirketler'den açıklama ekleyin")!);
    assert.equal(opened, 1);
    m.unmount();
    const e = form({ companyDescriptionEmpty: true });
    assert.ok(e.container.textContent?.includes("Yönetici, Ayarlar › Şirketler'den açıklama ekleyebilir."));
    e.unmount();
  });

  it("generating: no second send; AI failure keeps the slot with a retry; daily limit locks the form", async () => {
    const busy = form({ submitting: true });
    const submit = busy.container.querySelector("button[type='submit']")!;
    assert.equal(submit.getAttribute("aria-disabled"), "true");
    assert.equal(submit.textContent, "Hazırlanıyor…");
    fireEvent.submit(busy.container.querySelector("form")!);
    assert.equal(busy.sent.length, 0);
    assert.ok(busy.container.textContent?.includes("Taslak hazırlanıyor."));
    busy.unmount();

    const ai = await panel({ generate: async () => failure(503, "AI_UNAVAILABLE", "Taslak hazırlanamadı.") });
    fireEvent.submit(ai.container.querySelector("form")!);
    await tick();
    assert.ok(alertText(ai.container).includes("Taslak hazırlanamadı.Günlük hakkınızdan düşülmedi."));
    assert.ok(byText(ai.container, "Tekrar dene"));
    ai.unmount();

    const limit = await panel({}, { remaining: 0 });
    assert.ok(alertText(limit.container).includes("Bugünkü 30 taslak hakkı doldu."));
    assert.equal(limit.container.querySelector("[data-testid='outreach-quota']")?.textContent, "Bugün kalan taslak hakkı: 0 / 30");
    fireEvent.submit(limit.container.querySelector("form")!);
    await tick();
    assert.ok(!limit.out.log.some((l) => l.startsWith("generate")));
    assert.equal((limit.container.querySelector("#df-note") as HTMLTextAreaElement).disabled, true);
    limit.unmount();
  });
});

describe("Draft form — Öneriye dayandır (spec 0019 AC-8, AC-11)", () => {
  it("no proposal: no option and nothing about it is sent", () => {
    const { container, sent, unmount } = form();
    assert.equal(container.querySelector("#df-proposal"), null);
    assert.doesNotMatch(container.textContent!, /Öneriye dayandır/);
    fireEvent.submit(container.querySelector("form")!);
    assert.deepEqual(sent, [{ channel: "email", language: "tr" }]);
    unmount();
  });

  it("a proposal: the option is there and checked, with its hint; unchecking sends false", async () => {
    const { container, sent, unmount } = form({ proposalAt: "2026-12-16T11:05:00Z" });
    const box = container.querySelector("#df-proposal") as HTMLInputElement;
    assert.equal(box.type, "checkbox");
    assert.equal(box.checked, true);
    assert.equal(container.querySelector("label[for='df-proposal']")?.textContent?.trim(), "Öneriye dayandır");
    const hint = document.getElementById(box.getAttribute("aria-describedby")!)!;
    assert.match(hint.textContent!, /tarihli iş birliği önerisinin uyum özeti ve içerik fikirleri taslağa eklenir\. Öneri yoksa bu seçenek görünmez\.$/);
    fireEvent.submit(container.querySelector("form")!);
    fireEvent.click(box);
    assert.equal(box.checked, false);
    fireEvent.submit(container.querySelector("form")!);
    assert.deepEqual(sent, [
      { channel: "email", language: "tr", useProposal: true },
      { channel: "email", language: "tr", useProposal: false },
    ]);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("through the panel: the brand's proposal shows the option and the request carries it", async () => {
    const out = fakeOutreach([], { proposalAt: "2026-12-16T11:05:00Z" });
    const view = render(React.createElement(OutreachPanel, { workspace: wsOf("editor"), brand: brand("b1", "Lavanta Kozmetik", "candidate"), onBack: noop, onBrandChanged: noop, onDenied: noop, api: out.api, brands: fakeApi([]).api }));
    await findByTestId(view.container, "outreach-empty");
    fireEvent.click(byText(view.container, "İlk taslağı oluştur")!);
    const f = await findByTestId(view.container, "draft-form");
    assert.equal((f.querySelector("#df-proposal") as HTMLInputElement).checked, true);
    fireEvent.submit(f);
    await tick();
    assert.ok(out.log.some((l) => l.startsWith("generate ") && l.includes('"useProposal":true')));
    view.unmount();
  });
});
