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
const { render, fireEvent, waitFor, configure } = await import("@testing-library/react");
// R-03: under machine load the API-driven renders can exceed the 1 s default wait.
configure({ asyncUtilTimeout: 5000 });
const { default: userEvent } = await import("@testing-library/user-event");
const { BriefForm, checkBriefForm } = await import("../src/components/briefs/brief-form.tsx");
const { BriefsPanel } = await import("../src/components/briefs/briefs-panel.tsx");
const { fakeApi, brief } = await import("./briefs-fixtures.ts");

const AXE_OPTS = { rules: { "color-contrast": { enabled: false } } };
const NOW = new Date("2026-11-23T12:00:00+03:00");

function localPlus(hours: number) {
  const d = new Date(NOW.getTime() + hours * 3600_000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

const good = () => ({
  title: "Kış koleksiyonu tanıtımı",
  description: "Yeni kış koleksiyonunu tanıtan doğal ışıkta dikey video.",
  category: "fashion" as const,
  budget: "18.000",
  deadline: localPlus(48),
  guidelines: ["İlk 3 saniyede ürünü gösterin", ""],
});

describe("BriefForm — client checks mirror server rules", () => {
  it("valid values → TL to kuruş, offset deadline, blank guideline dropped", () => {
    const { input, errors } = checkBriefForm(good(), NOW);
    assert.deepEqual(errors, {});
    assert.equal(input?.budgetCents, 1_800_000);
    assert.match(input?.deadline ?? "", /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00[+-]\d{2}:\d{2}$/);
    assert.deepEqual(input?.guidelines, ["İlk 3 saniyede ürünü gösterin"]);
  });

  it("budget, deadline and title boundaries", () => {
    assert.equal(checkBriefForm({ ...good(), budget: "1" }, NOW).errors.budgetCents, undefined);
    assert.equal(checkBriefForm({ ...good(), budget: "10.000.000" }, NOW).errors.budgetCents, undefined);
    assert.ok(checkBriefForm({ ...good(), budget: "10.000.000,01" }, NOW).errors.budgetCents);
    assert.ok(checkBriefForm({ ...good(), budget: "0,99" }, NOW).errors.budgetCents);
    assert.ok(checkBriefForm({ ...good(), budget: "on bin" }, NOW).errors.budgetCents);
    assert.ok(checkBriefForm({ ...good(), deadline: localPlus(23) }, NOW).errors.deadline);
    assert.equal(checkBriefForm({ ...good(), deadline: localPlus(25) }, NOW).errors.deadline, undefined);
    assert.ok(checkBriefForm({ ...good(), title: "ab" }, NOW).errors.title);
  });
});

describe("BriefForm — states (AC-11)", () => {
  it("empty create form: labels, hints and both submit buttons", () => {
    const { getByLabelText, getByRole, unmount } = render(h(BriefForm, { mode: "create" }));
    for (const label of ["Başlık", "Açıklama", "Kategori", "Bütçe (TL)", "Son teslim tarihi ve saati"]) assert.ok(getByLabelText(label));
    assert.ok(getByRole("button", { name: "Taslak kaydet" }));
    assert.ok(getByRole("button", { name: "Yayınla" }));
    assert.equal(getByRole("heading", { level: 1 }).textContent, "Yeni brief");
    unmount();
  });

  it("field errors from the server: summary alert, aria-invalid and described-by", () => {
    const { getByRole, getByLabelText, unmount } = render(
      h(BriefForm, { mode: "create", fieldErrors: { budgetCents: "Bütçe 1 TL ile 10.000.000 TL arasında olmalıdır.", deadline: "Son teslim tarihi en erken 24 saat." } })
    );
    assert.ok(getByRole("alert").textContent?.includes("2 alanı düzeltin"));
    const budget = getByLabelText("Bütçe (TL)");
    assert.equal(budget.getAttribute("aria-invalid"), "true");
    const describedBy = budget.getAttribute("aria-describedby") ?? "";
    assert.ok(describedBy.split(" ").includes("f-budget-error"));
    assert.equal(document.getElementById("f-budget-error")?.textContent, "Bütçe 1 TL ile 10.000.000 TL arasında olmalıdır.");
    unmount();
  });

  it("guideline error is tied to the guideline inputs and the summary link target exists (review L-1)", () => {
    const msg = "Her yönerge 1–300 karakter olmalıdır.";
    const { getByRole, getByLabelText, unmount } = render(h(BriefForm, { mode: "create", fieldErrors: { guidelines: msg } }));
    const input = getByLabelText("Yönerge 1");
    assert.equal(input.getAttribute("aria-invalid"), "true");
    assert.ok((input.getAttribute("aria-describedby") ?? "").split(" ").includes("f-guide-error"));
    assert.equal(document.getElementById("f-guide-error")?.textContent, msg);
    const fieldset = document.getElementById("f-guide");
    assert.equal(fieldset?.tagName, "FIELDSET");
    assert.ok((fieldset?.getAttribute("aria-describedby") ?? "").includes("f-guide-error"));
    assert.equal(getByRole("link", { name: "Yönergeler" }).getAttribute("href"), "#f-guide");
    unmount();
  });

  it("guideline summary link still has a target when every guideline row is removed (review L-1)", async () => {
    const { getByRole, rerender, unmount } = render(h(BriefForm, { mode: "create" }));
    await userEvent.setup({ document }).click(getByRole("button", { name: "Yönerge 1’i kaldır" }));
    rerender(h(BriefForm, { mode: "create", fieldErrors: { guidelines: "Yönerge hatası" } }));
    assert.equal(document.getElementById("f-guide")?.tagName, "FIELDSET");
    unmount();
  });

  it("submitting: buttons disabled and a second submit is ignored", async () => {
    let submits = 0;
    const { getByRole, unmount } = render(h(BriefForm, { mode: "create", submitting: "publish", onSubmit: () => submits++ }));
    const publish = getByRole("button", { name: "Yayınlanıyor…" });
    assert.equal((publish as HTMLButtonElement).disabled, true);
    assert.equal((getByRole("button", { name: "Taslak kaydet" }) as HTMLButtonElement).disabled, true);
    fireEvent.submit(publish.closest("form")!);
    assert.equal(submits, 0);
    unmount();
  });

  it("offline keeps typed values and offers retry", async () => {
    const user = userEvent.setup({ document });
    const { getByLabelText, rerender, getByRole, unmount } = render(h(BriefForm, { mode: "create" }));
    await user.type(getByLabelText("Başlık"), "Kalıcı başlık");
    rerender(h(BriefForm, { mode: "create", offline: true }));
    assert.equal((getByLabelText("Başlık") as HTMLInputElement).value, "Kalıcı başlık");
    assert.ok(getByRole("button", { name: "Tekrar dene" }));
    unmount();
  });

  it("edit mode prefills the draft and has no publish button", () => {
    const { getByLabelText, queryByRole, unmount } = render(h(BriefForm, { mode: "edit", initial: brief({ status: "draft", budgetCents: 1_800_050 }) }));
    assert.equal((getByLabelText("Başlık") as HTMLInputElement).value, "Kış koleksiyonu tanıtımı");
    assert.equal((getByLabelText("Bütçe (TL)") as HTMLInputElement).value, "18.000,5");
    assert.equal(queryByRole("button", { name: "Yayınla" }), null);
    unmount();
  });

  it("axe-core: empty and error states have no violations (AC-12)", async () => {
    for (const el of [h(BriefForm, { mode: "create" }), h(BriefForm, { mode: "create", fieldErrors: { title: "Başlık en az 3 karakter olmalı." } }), h(BriefForm, { mode: "create", fieldErrors: { guidelines: "Her yönerge 1–300 karakter olmalıdır." } })]) {
      const { container, unmount } = render(el);
      const results = await axe.run(container, AXE_OPTS);
      assert.deepEqual(results.violations.map((v) => v.id), []);
      unmount();
    }
  });
});

describe("BriefsPanel — keyboard brand flow (AC-12)", () => {
  it("Tab to 'Yeni brief', fill the form with the keyboard, Enter publishes", async () => {
    const api = fakeApi({ list: async () => ({ ok: true, data: { briefs: [] } }) });
    const user = userEvent.setup({ document });
    const { findByTestId, getByLabelText, unmount } = render(h(BriefsPanel, { user: { email: "marka@ornek.com", role: "brand" }, api }));
    await findByTestId("briefs-empty-state");
    await user.tab();
    assert.equal(document.activeElement?.textContent, "+ Yeni brief");
    await user.keyboard("{Enter}");
    await findByTestId("brief-form");
    await user.click(getByLabelText("Başlık"));
    await user.keyboard("Klavye ile brief");
    await user.tab();
    assert.equal(document.activeElement?.id, "f-desc");
    await user.keyboard("Klavyeyle yazılmış açıklama metni.");
    await user.tab();
    assert.equal(document.activeElement?.id, "f-cat");
    await user.tab();
    assert.equal(document.activeElement?.id, "f-budget");
    await user.keyboard("2.500");
    // Native date pickers are browser chrome; the value is set directly.
    fireEvent.change(getByLabelText("Son teslim tarihi ve saati"), { target: { value: localPlus(24 * 30) } });
    await user.click(getByLabelText("Başlık"));
    await user.keyboard("{Enter}");
    await waitFor(() => assert.ok(api.calls.includes("create")));
    const [input] = api.args.create as [Record<string, unknown>];
    assert.equal(input.title, "Klavye ile brief");
    assert.equal(input.budgetCents, 250_000);
    assert.equal(input.publish, true);
    unmount();
  });

  it("server field errors land on the fields; a second click while sending is ignored", async () => {
    let resolve!: (v: unknown) => void;
    const api = fakeApi({
      list: async () => ({ ok: true, data: { briefs: [] } }),
      create: () =>
        new Promise((r) => {
          resolve = r;
        }) as never,
    });
    const user = userEvent.setup({ document });
    const { findByTestId, getByLabelText, getByRole, findByRole, unmount } = render(h(BriefsPanel, { user: { email: "m@o.com", role: "brand" }, api }));
    await user.click(await findByRole("button", { name: "İlk briefinizi oluşturun" }));
    await findByTestId("brief-form");
    await user.type(getByLabelText("Başlık"), "Sunucu reddi testi");
    await user.type(getByLabelText("Açıklama"), "Sunucunun reddettiği bir açıklama.");
    await user.type(getByLabelText("Bütçe (TL)"), "18.000");
    fireEvent.change(getByLabelText("Son teslim tarihi ve saati"), { target: { value: localPlus(24 * 30) } });
    await user.click(getByRole("button", { name: "Yayınla" }));
    await user.click(getByRole("button", { name: "Yayınlanıyor…" }));
    assert.equal(api.calls.filter((c) => c === "create").length, 1);
    resolve({ ok: false, status: 422, offline: false, code: "VALIDATION_FAILED", message: "Girilen bilgiler geçersiz.", details: [{ field: "deadline", code: "DEADLINE_RANGE", message: "Son teslim tarihi en erken 24 saat, en geç 365 gün sonrası olabilir." }] });
    await waitFor(() => assert.equal(document.getElementById("f-deadline-error")?.textContent, "Son teslim tarihi en erken 24 saat, en geç 365 gün sonrası olabilir."));
    assert.equal(getByLabelText("Son teslim tarihi ve saati").getAttribute("aria-invalid"), "true");
    unmount();
  });
});
