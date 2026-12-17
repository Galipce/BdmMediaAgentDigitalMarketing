import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { brand, failure, fakeApi, wsOf } from "./brands-fixtures.ts";

const React = await import("react");
const { render, fireEvent, findByTestId, findByText, findAllByText, configure }= await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { BrandForm, checkBrandForm, toInput, EMPTY_VALUES } = await import("../src/components/brands/brand-form.tsx");
const { BrandsPanel } = await import("../src/components/brands/brands-panel.tsx");

const noop = () => {};
function renderForm(props: Record<string, unknown> = {}) {
  const sent: unknown[] = [];
  const opened: string[] = [];
  const view = render(
    React.createElement(BrandForm, {
      mode: "add",
      submitting: false,
      failure: null,
      onSubmit: (i: unknown) => sent.push(i),
      onCancel: noop,
      onOpenBrand: (id: string) => opened.push(id),
      ...props,
    }),
  );
  return { ...view, sent, opened };
}
const summaryText = (root: Element) => root.querySelector("[data-testid='brand-form-summary']")?.textContent ?? "";

describe("Brand form (spec 0012)", () => {
  it("field limits as the server's (AC-3)", () => {
    const v = (over: Partial<typeof EMPTY_VALUES>) => checkBrandForm({ ...EMPTY_VALUES, name: "Lavanta", ...over });
    assert.deepEqual(v({ name: "L" }), {});
    assert.deepEqual(v({ name: "x".repeat(80) }), {});
    assert.ok(v({ name: "   " }).name);
    assert.ok(v({ name: "x".repeat(81) }).name);
    assert.deepEqual(v({ instagram: "a".repeat(30) }), {});
    assert.deepEqual(v({ instagram: "@lavanta" }), {});
    assert.ok(v({ instagram: "a".repeat(31) }).instagram);
    assert.ok(v({ instagram: "lav anta" }).instagram);
    assert.ok(v({ instagram: "lavanta!" }).instagram);
    assert.ok(v({ email: "lavanta" }).email);
    assert.ok(v({ website: "lavanta.com" }).website);
    assert.deepEqual(v({ website: "https://lavanta.com" }), {});
    assert.deepEqual(v({ category: "x".repeat(40) }), {});
    assert.ok(v({ category: "x".repeat(41) }).category);
    assert.deepEqual(v({ note: "x".repeat(2000) }), {});
    assert.ok(v({ note: "x".repeat(2001) }).note);
  });

  it("sends trimmed text; on add empty optionals are left out, on edit they clear and no stage is sent", () => {
    const values = { ...EMPTY_VALUES, name: " Lavanta ", instagram: " @lavanta ", stage: "agreed" as const };
    assert.deepEqual(toInput(values, "add"), { name: "Lavanta", instagram: "@lavanta", stage: "agreed" });
    // spec 0015 supersedes 0012/AC-5 (e-mail edit): editing sends no e-mail; contacts are managed apart (G-2)
    assert.deepEqual(toInput({ ...values, email: "eski@lavanta.com" }, "edit"), { name: "Lavanta", instagram: "@lavanta", website: "", category: "", note: "", product: "", audience: "", tone: "" });
    assert.deepEqual(toInput({ ...values, email: " pr@lavanta.com " }, "add"), { name: "Lavanta", instagram: "@lavanta", email: "pr@lavanta.com", stage: "agreed" });
  });

  it("G-2: the e-mail field is there when adding only, with the primary-contact hint", () => {
    const add = renderForm();
    assert.ok(add.container.querySelector("#bf-email"));
    assert.match(add.container.querySelector("#bf-email-help")!.textContent!, /birincil iletişim kişisi/);
    add.unmount();
    const edit = renderForm({ mode: "edit", initial: { ...EMPTY_VALUES, name: "Lavanta" }, brandName: "Lavanta" });
    assert.equal(edit.container.querySelector("#bf-email"), null);
    edit.unmount();
  });

  it("field errors: the summary, the messages tied to the fields, focus on the first bad field", async () => {
    const { container, sent, unmount } = renderForm();
    const form = container.querySelector("form")!;
    fireEvent.change(container.querySelector("#bf-instagram")!, { target: { value: "lav anta" } });
    fireEvent.submit(form);
    assert.equal(sent.length, 0);
    assert.equal(summaryText(container), "Marka eklenmedi: 2 alanı düzeltin.");
    assert.equal(container.querySelector("[data-testid='brand-form-summary']")?.getAttribute("role"), "alert");
    const name = container.querySelector("#bf-name")!;
    assert.equal(name.getAttribute("aria-invalid"), "true");
    assert.equal(document.getElementById(name.getAttribute("aria-describedby")!)?.textContent, "Marka adını yazın (1–80 karakter).");
    assert.equal(document.activeElement, name);
    // every field has a visible label
    for (const id of ["bf-name", "bf-instagram", "bf-category", "bf-email", "bf-website", "bf-stage", "bf-note"]) {
      assert.ok(container.querySelector(`label[for='${id}']`), id);
    }
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("duplicate links the existing brand (AC-4)", async () => {
    const taken = { field: "instagram" as const, message: "Bu Instagram kullanıcı adıyla bir marka zaten kayıtlı.", brandId: "b1", brandName: "Lavanta" };
    const { container, opened, rerender, unmount } = renderForm();
    fireEvent.change(container.querySelector("#bf-name")!, { target: { value: "Lavanta 2" } });
    fireEvent.change(container.querySelector("#bf-instagram")!, { target: { value: "@LAVANTA" } });
    rerender(
      React.createElement(BrandForm, { mode: "add", submitting: false, failure: { taken }, onSubmit: noop, onCancel: noop, onOpenBrand: (id: string) => opened.push(id) }),
    );
    assert.equal(summaryText(container).startsWith("Marka eklenmedi: bu Instagram kullanıcı adıyla"), true);
    assert.equal(container.querySelector("#bf-instagram-help")?.textContent, "@lavanta bu şirkette zaten kayıtlı (büyük/küçük harf farkı yok sayılır).");
    assert.equal(document.activeElement, container.querySelector("#bf-instagram"));
    const open = [...container.querySelectorAll("button")].find((b) => b.textContent === "Var olan markayı aç: Lavanta")!;
    fireEvent.click(open);
    assert.deepEqual(opened, ["b1"]);
    unmount();
  });

  it("the duplicate-handle message lowercases ASCII: @ISIK reads @isik, never @ısık (review round 2 Low-1)", () => {
    const taken = { field: "instagram" as const, message: "Bu Instagram kullanıcı adıyla bir marka zaten kayıtlı.", brandId: "b1", brandName: "Işık" };
    const { container, rerender, unmount } = renderForm();
    fireEvent.change(container.querySelector("#bf-name")!, { target: { value: "Işık 2" } });
    fireEvent.change(container.querySelector("#bf-instagram")!, { target: { value: "@ISIK" } });
    rerender(React.createElement(BrandForm, { mode: "add", submitting: false, failure: { taken }, onSubmit: noop, onCancel: noop, onOpenBrand: noop }));
    assert.equal(container.querySelector("#bf-instagram-help")?.textContent, "@isik bu şirkette zaten kayıtlı (büyük/küçük harf farkı yok sayılır).");
    unmount();
  });

  it("duplicate through the panel opens the existing brand", async () => {
    const { api } = fakeApi([brand("b1", "Lavanta", "agreed")], {
      create: async () =>
        failure(409, "BRAND_TAKEN", "Bu adla bir marka bu şirkette zaten kayıtlı.", [
          { field: "name", code: "BRAND_TAKEN", message: "…", brandId: "b1", brandName: "Lavanta" },
        ]),
    });
    const { container, unmount } = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api }));
    await findByTestId(container, "brands-panel");
    fireEvent.click([...container.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Marka ekle")!);
    const form = await findByTestId(container, "brand-form");
    fireEvent.change(form.querySelector("#bf-name")!, { target: { value: "LAVANTA" } });
    fireEvent.submit(form.querySelector("form")!);
    const link = await findByText(container, "Var olan markayı aç: Lavanta");
    assert.equal(container.querySelector("#bf-name-help")?.textContent, "Bu adla bir marka bu şirkette zaten kayıtlı (büyük/küçük harf farkı yok sayılır).");
    fireEvent.click(link);
    const detail = await findByTestId(container, "brand-detail");
    assert.equal(detail.querySelector("h2")?.textContent, "Lavanta");
    unmount();
  });

  it("server field errors show at the fields; a general error shows in the summary", () => {
    const { container, rerender, unmount } = renderForm({ failure: { fields: { email: "Geçerli bir e-posta adresi girin (örn. ad@alanadi.com)." } } });
    assert.equal(summaryText(container), "Marka eklenmedi: 1 alanı düzeltin.");
    assert.equal(container.querySelector("#bf-email")?.getAttribute("aria-invalid"), "true");
    rerender(React.createElement(BrandForm, { mode: "edit", initial: EMPTY_VALUES, brandName: "Lavanta", submitting: false, failure: { message: "Sunucuya ulaşılamıyor." }, onSubmit: noop, onCancel: noop, onOpenBrand: noop }));
    assert.equal(summaryText(container), "Marka kaydedilmedi: Sunucuya ulaşılamıyor.");
    unmount();
  });

  it("while submitting the button refuses a second send (AC-12)", () => {
    const { container, sent, unmount } = renderForm({ submitting: true, initial: { ...EMPTY_VALUES, name: "Lavanta" } });
    const submit = container.querySelector("button[type='submit']")!;
    assert.equal(submit.getAttribute("aria-disabled"), "true");
    assert.equal(submit.textContent, "Kaydediliyor…");
    fireEvent.submit(container.querySelector("form")!);
    fireEvent.submit(container.querySelector("form")!);
    assert.equal(sent.length, 0);
    unmount();
  });

  it("opening the form moves the focus to its title (verify round 1 G-3)", () => {
    const add = renderForm();
    assert.equal(document.activeElement, add.container.querySelector("#bf-title"));
    assert.equal(document.activeElement?.textContent, "Marka ekle");
    add.unmount();
    const edit = renderForm({ mode: "edit", initial: { ...EMPTY_VALUES, name: "Lavanta" }, brandName: "Lavanta" });
    assert.equal(document.activeElement?.textContent, "Markayı düzenle");
    edit.unmount();
  });

  it("edit mode: title, back link with the brand's name, no stage field", () => {
    const { container, unmount } = renderForm({ mode: "edit", initial: { ...EMPTY_VALUES, name: "Lavanta" }, brandName: "Lavanta" });
    assert.equal(container.querySelector("h2")?.textContent, "Markayı düzenle");
    assert.equal(container.querySelector("button")?.textContent, "‹ Lavanta");
    assert.equal(container.querySelector("#bf-stage"), null);
    assert.equal(container.querySelector("button[type='submit']")?.textContent, "Değişiklikleri kaydet");
    unmount();
  });
});

describe("Brand form — proposal fields (spec 0019 AC-1, AC-11)", () => {
  it("300 accepted, 301 refused with the design's message, trimmed before counting", () => {
    const v = (over: Partial<typeof EMPTY_VALUES>) => checkBrandForm({ ...EMPTY_VALUES, name: "Lumen", ...over });
    assert.deepEqual(v({ product: "x".repeat(300), audience: ` ${"x".repeat(300)} `, tone: "x".repeat(300) }), {});
    assert.equal(v({ audience: "x".repeat(301) }).audience, "Hedef kitle en fazla 300 karakter olmalı (şu an 301).");
    assert.equal(v({ product: "x".repeat(301) }).product, "Ürün/hizmet en fazla 300 karakter olmalı (şu an 301).");
    assert.equal(v({ tone: "x".repeat(301) }).tone, "Marka tonu ve değerleri en fazla 300 karakter olmalı (şu an 301).");
  });

  it("sent trimmed; on add empty ones are left out, on edit an empty one clears", () => {
    const values = { ...EMPTY_VALUES, name: "Lumen", product: "  Serum  ", tone: "   " };
    assert.deepEqual(toInput(values, "add"), { name: "Lumen", product: "Serum", stage: "candidate" });
    const edit = toInput(values, "edit") as Record<string, string>;
    assert.equal(edit.product, "Serum");
    assert.equal(edit.audience, "");
    assert.equal(edit.tone, "");
  });

  it("grouped under 'İş birliği önerisi için' with labels, a live counter and the error bound to the field", async () => {
    const { container, sent, unmount } = renderForm({ mode: "edit", initial: { ...EMPTY_VALUES, name: "Lumen" }, brandName: "Lumen" });
    const legend = container.querySelector("fieldset legend");
    assert.equal(legend?.textContent, "İş birliği önerisi için");
    assert.match(container.querySelector("fieldset")!.textContent!, /Bu üç alan yalnızca öneriye gider; öneriye dayalı taslaklar öneriyi kullanır\. Not alanı gitmez\./);
    for (const [id, label] of [["bf-product", "Ürün/hizmet (isteğe bağlı)"], ["bf-audience", "Hedef kitle (isteğe bağlı)"], ["bf-tone", "Marka tonu ve değerleri (isteğe bağlı)"]]) {
      assert.equal(container.querySelector(`label[for='${id}']`)?.textContent, label, id);
      assert.equal(container.querySelector(`#${id}`)?.tagName, "TEXTAREA", id);
    }
    assert.equal(container.querySelector("#bf-tone")?.getAttribute("placeholder"), "Örn. samimi, sade; hayvan deneyi yok");
    const audience = container.querySelector("#bf-audience")!;
    fireEvent.change(container.querySelector("#bf-product")!, { target: { value: "Vegan cilt bakım serisi; serum ve nemlendirici" } });
    assert.equal(container.querySelector("#bf-product-count")?.textContent, "46 / 300");
    fireEvent.change(audience, { target: { value: "y".repeat(301) } });
    assert.equal(container.querySelector("#bf-audience-count")?.textContent, "301 / 300");
    fireEvent.submit(container.querySelector("form")!);
    assert.equal(sent.length, 0);
    assert.equal(summaryText(container), "Marka kaydedilmedi: 1 alanı düzeltin.");
    assert.equal(audience.getAttribute("aria-invalid"), "true");
    const described = audience.getAttribute("aria-describedby")!.split(" ").map((id) => document.getElementById(id)?.textContent);
    assert.deepEqual(described, ["Hedef kitle en fazla 300 karakter olmalı (şu an 301).", "301 / 300"]);
    assert.equal(document.activeElement, audience);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("server field errors for the new fields show at the field", () => {
    const { container, unmount } = renderForm({ failure: { fields: { tone: "Marka tonu ve değerleri en fazla 300 karakter olmalı (şu an 301)." } } });
    assert.equal(container.querySelector("#bf-tone")?.getAttribute("aria-invalid"), "true");
    assert.equal(container.querySelector("#bf-tone-err")?.textContent, "Marka tonu ve değerleri en fazla 300 karakter olmalı (şu an 301).");
    unmount();
  });
});
