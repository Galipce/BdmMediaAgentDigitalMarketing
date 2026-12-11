import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { Contact } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";
import { AYSE, MERT, PR, contact, fakeContacts } from "./contacts-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { BrandContacts, checkContact } = await import("../src/components/brands/brand-contacts.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const byLabel = (root: Element, label: string) => root.querySelector(`button[aria-label='${label}']`) as HTMLButtonElement | null;

/** The component with its list kept in state, as the brand page keeps it. */
function mount(start: Contact[], canWrite = true, answer?: (call: string) => unknown) {
  const fake = fakeContacts(start, answer);
  const gone: string[] = [];
  function Host() {
    const [list, setList] = React.useState(start);
    return React.createElement(BrandContacts, {
      workspaceId: "a",
      brandId: "b1",
      contacts: list,
      canWrite,
      api: fake.api,
      onChange: setList,
      onGone: () => gone.push("gone"),
    });
  }
  return { ...render(React.createElement(Host)), fake, gone };
}

const rows = (root: Element) => [...root.querySelectorAll("[data-testid='contact-list'] li")].map((li) => li.textContent ?? "");

describe("Brand contacts (spec 0015)", () => {
  it("list primary first: name, e-mail, the Birincil badge in text; count of five (CB-1, G-8)", async () => {
    const { container, unmount } = mount([PR, AYSE, MERT]);
    const lines = rows(container);
    assert.equal(lines.length, 3);
    assert.ok(lines[0].startsWith("pr@lavanta-ornek.comBirincil"), lines[0]);
    assert.ok(lines[0].includes("Ad girilmemiş"));
    assert.ok(lines[1].startsWith("Ayşe Yılmaz — PRayse@lavanta-ornek.com"), lines[1]);
    assert.equal(container.querySelectorAll("[data-testid='primary-badge']").length, 1);
    assert.equal(container.querySelector("[data-testid='contacts-count']")?.textContent, "3 / 5");
    assert.ok(container.querySelector("a[href='mailto:ayse@lavanta-ornek.com']"));
    // every control names its contact
    assert.ok(byLabel(container, "Düzenle: Ayşe Yılmaz — PR"));
    assert.ok(byLabel(container, "Sil: pr@lavanta-ornek.com"));
    assert.equal(byLabel(container, "Birincil yap: pr@lavanta-ornek.com"), null);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("viewer has no controls; an empty list says who adds (CB-1)", async () => {
    const { container, unmount } = mount([PR, AYSE], false);
    assert.equal(container.querySelectorAll("button").length, 0);
    assert.equal(rows(container).length, 2);
    unmount();
    const empty = mount([], false);
    assert.match(empty.container.textContent!, /Henüz iletişim kişisi yok\./);
    assert.match(empty.container.textContent!, /Kişileri bu şirketin Editörü ya da Yöneticisi ekler\./);
    assert.equal(empty.container.querySelectorAll("button").length, 0);
    empty.unmount();
  });

  it("adds the first contact, then another; edits a name; makes primary; deletes with confirmation", async () => {
    const { container, fake, unmount } = mount([]);
    fireEvent.click(byText(container, "İlk kişiyi ekle")!);
    await tick();
    assert.equal(document.activeElement?.id, "cf-email");
    fireEvent.change(container.querySelector("#cf-email")!, { target: { value: " pr@lavanta-ornek.com " } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    assert.deepEqual(fake.log, ["add pr@lavanta-ornek.com"]);
    assert.equal(rows(container).length, 1);
    assert.ok(rows(container)[0].includes("Birincil"));
    fireEvent.click(byText(container, "+ Kişi ekle")!);
    fireEvent.change(container.querySelector("#cf-email")!, { target: { value: "ayse@lavanta-ornek.com" } });
    fireEvent.change(container.querySelector("#cf-name")!, { target: { value: "Ayşe" } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    fireEvent.click(byLabel(container, "Düzenle: Ayşe")!);
    assert.match(container.querySelector("#cf-title")!.textContent!, /Kişiyi düzenle: Ayşe/);
    assert.equal((container.querySelector("#cf-email") as HTMLInputElement).value, "ayse@lavanta-ornek.com");
    fireEvent.change(container.querySelector("#cf-name")!, { target: { value: "Ayşe — PR" } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    fireEvent.click(byLabel(container, "Birincil yap: Ayşe — PR")!);
    await tick();
    assert.ok(rows(container)[0].startsWith("Ayşe — PR"));
    fireEvent.click(byLabel(container, "Sil: Ayşe — PR")!);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.match(dialog.textContent!, /Ayşe — PR silinsin mi\?/);
    assert.match(dialog.textContent!, /bir sonraki kişi, pr@lavanta-ornek\.com, birincil olur/);
    assert.match(dialog.textContent!, /alıcı kayıtları değişmez/);
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.keyDown(document, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    fireEvent.click(byLabel(container, "Sil: Ayşe — PR")!);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Kişiyi sil")!);
    await tick();
    assert.equal(rows(container).length, 1);
    assert.ok(rows(container)[0].includes("Birincil"));
    assert.deepEqual(fake.log.slice(2), ['edit c2 {"email":"ayse@lavanta-ornek.com","name":"Ayşe — PR"}', "primary c2", "remove c2"]);
    unmount();
  });

  it("limit hides add: five contacts, the reason shown (C-4)", async () => {
    const five = [PR, AYSE, MERT, contact("c4", "selin@ajans-ornek.com"), contact("c5", "deniz@lavanta-ornek.com")];
    const { container, unmount } = mount(five);
    assert.equal(byText(container, "+ Kişi ekle"), undefined);
    assert.match(container.textContent!, /en fazla 5 iletişim kişisi olabilir/);
    assert.equal(container.querySelector("[data-testid='contacts-count']")?.textContent, "5 / 5");
    unmount();
  });

  it("errors: e-mail rule and the 60-character name, at the fields, nothing sent (CB-2)", async () => {
    assert.deepEqual(checkContact("pr@lavanta-ornek.com", ""), {});
    assert.ok(checkContact("", "").email);
    assert.ok(checkContact("pr@lavanta", "").email);
    assert.ok(checkContact("pr@lavanta.com?bcc=a@b.co", "").email);
    assert.deepEqual(checkContact("pr@lavanta.com", "n".repeat(60)), {});
    assert.ok(checkContact("pr@lavanta.com", "n".repeat(61)).name);
    const { container, fake, unmount } = mount([PR]);
    fireEvent.click(byText(container, "+ Kişi ekle")!);
    fireEvent.change(container.querySelector("#cf-email")!, { target: { value: "ayse@lavanta" } });
    fireEvent.change(container.querySelector("#cf-name")!, { target: { value: "n".repeat(64) } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    assert.deepEqual(fake.log, []);
    assert.equal(container.querySelector("[data-testid='contact-form-alert']")?.textContent, "Kaydedilmedi: 2 alanı düzeltin.");
    assert.equal(container.querySelector("#cf-email")?.getAttribute("aria-invalid"), "true");
    assert.match(container.querySelector("#cf-name-msg")!.textContent!, /en fazla 60 karakter olabilir \(şu an 64\)/);
    assert.equal(document.activeElement?.id, "cf-email");
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("duplicate: the server's taken answer at the e-mail field; a gone brand goes to the page (CB-2)", async () => {
    const { container, unmount } = mount([PR, AYSE]);
    fireEvent.click(byText(container, "+ Kişi ekle")!);
    fireEvent.change(container.querySelector("#cf-email")!, { target: { value: " AYSE@lavanta-ornek.com" } });
    fireEvent.submit(container.querySelector("form")!);
    await tick();
    assert.equal(container.querySelector("[data-testid='contact-form-alert']")!.textContent, "Kaydedilmedi: Bu adres bu markanın kişilerinde zaten kayıtlı.");
    assert.equal(container.querySelector("#cf-email")?.getAttribute("aria-invalid"), "true");
    assert.match(container.querySelector("#cf-email-msg")!.textContent!, /zaten kayıtlı/);
    assert.equal(rows(container).length, 2);
    unmount();
    const gone = mount([PR], true, () => failure(404, "BRAND_NOT_FOUND", "Marka bulunamadı."));
    fireEvent.click(byText(gone.container, "+ Kişi ekle")!);
    fireEvent.change(gone.container.querySelector("#cf-email")!, { target: { value: "x@y.co" } });
    fireEvent.submit(gone.container.querySelector("form")!);
    await tick();
    assert.deepEqual(gone.gone, ["gone"]);
    gone.unmount();
  });
});
