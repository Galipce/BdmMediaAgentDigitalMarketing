import { axeViolations, dom } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { MemberInput } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act } = await import("@testing-library/react");
const { default: userEvent } = await import("@testing-library/user-event");
const { MemberForm } = await import("../src/components/settings/member-form.tsx");
type Props = Parameters<typeof MemberForm>[0];

const WORKSPACES = [
  { id: "b", name: "Badem Kahvaltı ve Gözleme Evi" },
  { id: "a", name: "thedidivibe" },
  { id: "c", name: "Üçüncü Şirket" },
];
const INFO = "Geçici parolayı kişiye güvenli bir yoldan kendiniz iletin. Kaydettikten sonra hiçbir ekranda tekrar gösterilmez.";
const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

function setup(props: Partial<Props> = {}) {
  const sent: MemberInput[] = [];
  const base: Props = { workspaces: WORKSPACES, onSubmit: (i) => { sent.push(i); }, onCancel: () => {}, ...props };
  const view = render(React.createElement(MemberForm, base));
  const form = view.container.querySelector("[data-testid='member-form']") as HTMLFormElement;
  const rerender = (next: Partial<Props>) => view.rerender(React.createElement(MemberForm, { ...base, ...next }));
  return { ...view, form, sent, rerender };
}
const fill = (form: HTMLElement, email: string, pass: string) => {
  fireEvent.change(form.querySelector("#mf-email")!, { target: { value: email } });
  fireEvent.change(form.querySelector("#mf-pass")!, { target: { value: pass } });
};
const summary = (form: HTMLElement) => form.querySelector("[data-testid='member-form-summary']")!;

describe("Member form: a role per workspace (spec 0011)", () => {
  it("lists a role field per workspace in the given order, none preselected (CB-1)", async () => {
    const { form, unmount } = setup();
    const legend = form.querySelector("fieldset > legend");
    assert.equal(legend?.textContent, "Şirket rolleri (isteğe bağlı, sonra da verilebilir)");
    const selects = [...form.querySelectorAll("fieldset select")] as HTMLSelectElement[];
    // the given order, never sorted
    assert.deepEqual(selects.map((s) => s.id), ["mf-role-b", "mf-role-a", "mf-role-c"]);
    for (const [i, s] of selects.entries()) {
      // each labelled by its workspace's name
      assert.equal(form.querySelector(`label[for='${s.id}']`)?.textContent, WORKSPACES[i].name);
      assert.deepEqual([...s.options].map((o) => o.textContent), ["Erişim yok", "İzleyici", "Editör", "Yönetici"]);
      assert.equal(s.value, "");
      assert.equal(s.selectedOptions[0].textContent, "Erişim yok");
    }
    // two columns when wide, one when narrow: no media query, the grid wraps by itself
    const grid = selects[0].parentElement!.parentElement as HTMLElement;
    assert.equal(grid.style.gridTemplateColumns, "repeat(auto-fill, minmax(min(100%, 240px), 1fr))");
    assert.deepEqual(await axeViolations(form), []);
    unmount();
  });

  it("sends only the chosen roles (CB-2)", async () => {
    const { form, sent, unmount } = setup();
    fill(form, " Yeni.Uye@Ornek.com", "geciciSifre123");
    fireEvent.change(form.querySelector("#mf-role-a")!, { target: { value: "manager" } });
    fireEvent.change(form.querySelector("#mf-role-c")!, { target: { value: "viewer" } });
    fireEvent.submit(form);
    await tick();
    assert.deepEqual(sent, [{
      email: "yeni.uye@ornek.com",
      temporaryPassword: "geciciSifre123",
      workspaces: [{ workspaceId: "a", role: "manager" }, { workspaceId: "c", role: "viewer" }],
    }]);

    // a role chosen and put back to "Erişim yok": no role there; none left → no `workspaces` key at all
    fireEvent.change(form.querySelector("#mf-role-a")!, { target: { value: "" } });
    fireEvent.change(form.querySelector("#mf-role-c")!, { target: { value: "" } });
    fireEvent.submit(form);
    await tick();
    assert.deepEqual(sent[1], { email: "yeni.uye@ornek.com", temporaryPassword: "geciciSifre123" });
    assert.ok(!("workspaces" in sent[1]));
    unmount();
  });

  it("no workspaces: info text, no role fields, no roles sent (CB-3)", async () => {
    const { form, sent, unmount } = setup({ workspaces: [] });
    assert.equal(form.querySelector("[data-testid='member-form-no-workspaces']")?.textContent, "Henüz şirket yok; roller şirket oluşturulunca verilebilir.");
    assert.equal(form.querySelector("fieldset"), null);
    assert.equal(form.querySelector("select"), null);
    assert.deepEqual(await axeViolations(form), []);
    fill(form, "yeni@ornek.com", "geciciSifre123");
    fireEvent.submit(form);
    await tick();
    assert.deepEqual(sent, [{ email: "yeni@ornek.com", temporaryPassword: "geciciSifre123" }]);
    unmount();
  });

  it("error summary counts field errors and focuses the first (CB-4)", async () => {
    const { form, sent, rerender, unmount } = setup();
    assert.equal(summary(form).getAttribute("role"), "alert");
    assert.equal(summary(form).textContent, "");

    // two client-side field errors
    fireEvent.change(form.querySelector("#mf-role-b")!, { target: { value: "editor" } });
    fill(form, "olmaz", "12345");
    fireEvent.submit(form);
    await tick();
    assert.equal(summary(form).textContent, "Üye eklenmedi: 2 alanı düzeltin.");
    assert.equal(dom.window.document.activeElement?.id, "mf-email");
    assert.equal(sent.length, 0);
    // the error messages are tied to their fields; the input is kept
    assert.equal(form.querySelector("#mf-email")!.getAttribute("aria-describedby"), "mf-email-err");
    assert.equal(form.querySelector("#mf-email-err")?.textContent, "Geçerli bir e-posta adresi girin.");
    assert.equal(form.querySelector("#mf-pass-err")?.textContent, "Parola en az 10 karakter olmalı (şu an 5).");
    assert.equal((form.querySelector("#mf-role-b") as HTMLSelectElement).value, "editor");

    // one left: the count follows, the focus goes to the first bad field
    fill(form, "yeni@ornek.com", "12345");
    fireEvent.submit(form);
    await tick();
    assert.equal(summary(form).textContent, "Üye eklenmedi: 1 alanı düzeltin.");
    assert.equal(dom.window.document.activeElement?.id, "mf-pass");

    // the server's field errors count the same way, a role error focuses the first role field
    fill(form, "yeni@ornek.com", "geciciSifre123");
    fireEvent.submit(form);
    await tick();
    assert.equal(sent.length, 1);
    assert.equal(summary(form).textContent, "");
    rerender({ failure: { fields: { workspaces: "Rolü seçin: Yönetici, Editör ya da İzleyici." } } });
    await tick();
    assert.equal(summary(form).textContent, "Üye eklenmedi: 1 alanı düzeltin.");
    assert.equal(dom.window.document.activeElement?.id, "mf-role-b");
    assert.equal(form.querySelector("#mf-role-b")!.getAttribute("aria-describedby"), "mf-roles-err");

    // e-mail taken: its own summary, the field message stays (PB-2), focus on the e-mail
    rerender({ failure: { fields: { email: "Bu e-posta adresi zaten kullanımda." }, emailTaken: true } });
    await tick();
    assert.equal(summary(form).textContent, "Üye eklenmedi: bu e-postayla bir hesap zaten var.");
    assert.equal(form.querySelector("#mf-email-err")?.textContent, "Bu e-posta adresi zaten kullanımda.");
    assert.equal(dom.window.document.activeElement?.id, "mf-email");

    // any other refusal, or no server at all: "Üye eklenmedi: <message>"
    rerender({ failure: { message: "Şirket bulunamadı." } });
    await tick();
    assert.equal(summary(form).textContent, "Üye eklenmedi: Şirket bulunamadı.");
    assert.equal(form.querySelector("#mf-email-err"), null);
    assert.equal((form.querySelector("#mf-email") as HTMLInputElement).value, "yeni@ornek.com");
    assert.equal((form.querySelector("#mf-role-b") as HTMLSelectElement).value, "editor");
    assert.deepEqual(await axeViolations(form), []);

    // the next submit clears the last answer
    fireEvent.submit(form);
    await tick();
    assert.equal(summary(form).textContent, "");
    unmount();
  });

  it("info box always shown; submitting locks every field and sends once (CB-5)", async () => {
    const empty = setup({ workspaces: [] });
    assert.equal(empty.form.querySelector("[data-testid='member-form-info']")?.textContent, INFO);
    empty.unmount();

    const { form, sent, rerender, unmount } = setup();
    assert.equal(form.querySelector("[data-testid='member-form-info']")?.textContent, INFO);
    fill(form, "yeni@ornek.com", "geciciSifre123");
    fireEvent.submit(form);
    rerender({ submitting: true });
    await tick();
    const submit = form.querySelector("button[type='submit']")!;
    assert.equal(submit.textContent, "Ekleniyor…");
    assert.equal(submit.getAttribute("aria-disabled"), "true");
    for (const el of form.querySelectorAll("input, select")) assert.equal((el as HTMLInputElement).disabled, true, el.id);
    const cancel = [...form.querySelectorAll("button")].find((b) => b.textContent === "Vazgeç") as HTMLButtonElement;
    assert.equal(cancel.disabled, true);
    assert.equal(form.querySelector("[data-testid='member-form-info']")?.textContent, INFO);
    fireEvent.submit(form);
    fireEvent.submit(form);
    await tick();
    assert.equal(sent.length, 1);
    unmount();
  });

  it("is completed with the keyboard alone, every field labelled (PB-4)", async () => {
    const user = userEvent.setup({ document: dom.window.document });
    const { form, sent, unmount } = setup();
    // every field has a visible label
    for (const el of form.querySelectorAll("input, select")) {
      const label = form.querySelector(`label[for='${el.id}']`);
      assert.ok(label && label.textContent && !label.classList.contains("bdm-sr"), el.id);
    }
    await user.tab();
    assert.equal(dom.window.document.activeElement?.id, "mf-email");
    await user.keyboard("yeni@ornek.com");
    await user.tab();
    assert.equal(dom.window.document.activeElement?.id, "mf-pass");
    await user.keyboard("geciciSifre123");
    await user.tab();
    assert.equal(dom.window.document.activeElement?.id, "mf-role-b");
    await user.selectOptions(dom.window.document.activeElement as HTMLSelectElement, "editor");
    await user.tab();
    assert.equal(dom.window.document.activeElement?.id, "mf-role-a");
    await user.tab();
    assert.equal(dom.window.document.activeElement?.id, "mf-role-c");
    await user.tab();
    assert.equal(dom.window.document.activeElement?.textContent, "Üyeyi ekle");
    await user.keyboard("{Enter}");
    await tick();
    assert.deepEqual(sent, [{ email: "yeni@ornek.com", temporaryPassword: "geciciSifre123", workspaces: [{ workspaceId: "b", role: "editor" }] }]);
    await user.tab();
    assert.equal(dom.window.document.activeElement?.textContent, "Vazgeç");
    unmount();
  });
});
