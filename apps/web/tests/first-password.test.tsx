import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";

const React = await import("react");
const { render, fireEvent, act } = await import("@testing-library/react");
const { FirstPassword } = await import("../src/components/first-password.tsx");

type Res = { ok: true; data: null } | { ok: false; status: number; offline: boolean; code: string; message: string; details: { field: string; code: string; message: string }[] };

function setup(answer: () => Promise<Res>) {
  let calls = 0;
  let done = false;
  const api = { setPassword: async () => { calls++; return answer(); } };
  const view = render(React.createElement(FirstPassword, { email: "ece@ornek.com", onDone: () => { done = true; }, api }));
  const type = (id: string, v: string) => fireEvent.change(view.container.querySelector(`#${id}`) as HTMLInputElement, { target: { value: v } });
  const submit = () => fireEvent.submit(view.container.querySelector("form") as HTMLFormElement);
  return { ...view, type, submit, calls: () => calls, done: () => done };
}
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

describe("First sign-in password (spec 0010 AC-4, AC-11)", () => {
  it("empty state: two labelled password fields, one button, no axe violation", async () => {
    const v = setup(async () => ({ ok: true, data: null }));
    assert.equal(v.container.querySelector("h1")?.textContent, "Şifreni belirle");
    assert.ok(v.container.querySelector("label[for='fp-new']") && v.container.querySelector("label[for='fp-repeat']"));
    assert.deepEqual(await axeViolations(v.container), []);
    v.unmount();
  });

  it("a password against the rule is shown under its field and nothing is sent", async () => {
    const v = setup(async () => ({ ok: true, data: null }));
    v.type("fp-new", "kisa");
    v.type("fp-repeat", "kisa");
    v.submit();
    await tick();
    const input = v.container.querySelector("#fp-new") as HTMLInputElement;
    assert.equal(input.getAttribute("aria-invalid"), "true");
    assert.ok(input.getAttribute("aria-describedby")?.includes("fp-new-err"));
    assert.ok(v.container.textContent?.includes("Parola en az 10 karakter olmalı (şu an 4)."));
    assert.equal(document.activeElement, input);
    assert.equal(v.calls(), 0);
    v.unmount();
  });

  it("passwords that do not match", async () => {
    const v = setup(async () => ({ ok: true, data: null }));
    v.type("fp-new", "yeniSifrem12345");
    v.type("fp-repeat", "yeniSifrem1234x");
    v.submit();
    await tick();
    assert.ok(v.container.textContent?.includes("Şifreler eşleşmiyor."));
    assert.equal((v.container.querySelector("#fp-repeat") as HTMLInputElement).getAttribute("aria-invalid"), "true");
    assert.equal(v.calls(), 0);
    v.unmount();
  });

  it("submitting: the button allows no second send; success opens the panel", async () => {
    let release: (r: Res) => void = () => {};
    const v = setup(() => new Promise<Res>((r) => { release = r; }));
    v.type("fp-new", "yeniSifrem12345");
    v.type("fp-repeat", "yeniSifrem12345");
    v.submit();
    await tick();
    const button = v.container.querySelector("button[type='submit']") as HTMLButtonElement;
    assert.equal(button.getAttribute("aria-disabled"), "true");
    assert.equal(button.textContent, "Kaydediliyor…");
    v.submit();
    v.submit();
    assert.equal(v.calls(), 1);
    release({ ok: true, data: null });
    await tick();
    assert.equal(v.done(), true);
    v.unmount();
  });

  it("keyboard only: Tab reaches both fields and the button, Enter sends", async () => {
    const v = setup(async () => ({ ok: true, data: null }));
    const order = [...v.container.querySelectorAll("input, button")].map((e) => e.id || e.textContent);
    assert.deepEqual(order, ["fp-new", "fp-repeat", "Şifremi kaydet"]);
    v.type("fp-new", "yeniSifrem12345");
    v.type("fp-repeat", "yeniSifrem12345");
    fireEvent.submit(v.container.querySelector("#fp-repeat")!.closest("form")!);
    await tick();
    assert.equal(v.calls(), 1);
    v.unmount();
  });
});
