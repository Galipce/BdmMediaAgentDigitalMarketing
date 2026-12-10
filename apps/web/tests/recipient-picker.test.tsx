import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { Contact, Draft } from "@bdm/shared";
import { brand, failure, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach, makeDraft } from "./outreach-fixtures.ts";
import { APPROVED_EMAIL, connection, fakeGmail, sendCalls, sentDraft } from "./gmail-fixtures.ts";
import { AYSE, MERT, PR } from "./contacts-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findAllByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

/** The brand page's draft view with the brand's contacts kept in state (as BrandsPanel keeps them). */
async function picker(start: Contact[], o: { draft?: Draft; answer?: (force: boolean, r: unknown) => unknown; fresh?: Contact[] } = {}) {
  const out = fakeOutreach([makeDraft("d1"), o.draft ?? APPROVED_EMAIL]);
  Object.assign(out.api as object, sendCalls(out.drafts, out.log, o.answer));
  const b = brand("b1", "Lavanta Kozmetik", "contacted");
  // after "Alıcılar değişti" the page reads the brand again: `fresh` is what it finds then
  const brands = fakeApi([b], {}, { b1: o.fresh ?? start });
  const g = fakeGmail(connection());
  function Host() {
    const [contacts, setContacts] = React.useState(start);
    return React.createElement(OutreachPanel, {
      workspace: wsOf("manager"), brand: b, contacts, onBack: noop, onDenied: noop,
      onBrandChanged: (d: { contacts: Contact[] }) => setContacts(d.contacts),
      api: out.api, brands: brands.api, gmail: g.api,
    });
  }
  const v = render(React.createElement(Host));
  await findAllByTestId(v.container, "draft-row");
  fireEvent.click(v.container.querySelectorAll("[data-testid='draft-row']")[0]);
  await findByTestId(v.container, "draft-view");
  await tick();
  return { ...v, out, brands };
}

const dialogOf = (root: Element) => root.querySelector("[role='dialog']")!;
const groups = (root: Element) => [...dialogOf(root).querySelectorAll("[data-testid='recipient']")];
const choose = (group: Element, value: "to" | "cc" | "none") => fireEvent.click(group.querySelector(`input[value='${value}']`)!);
const checked = (group: Element) => (group.querySelector("input:checked") as HTMLInputElement).value;

describe("Recipient choice (spec 0015)", () => {
  it("primary defaults to To, the others to Gönderme; each contact is a labelled radio group (C-3)", async () => {
    const { container, out, unmount } = await picker([PR, AYSE, MERT]);
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    const g = groups(container);
    assert.equal(g.length, 3);
    assert.deepEqual(g.map(checked), ["to", "none", "none"]);
    assert.ok(g[0].querySelector("legend")!.textContent!.includes("pr@lavanta-ornek.com"));
    assert.ok(g[0].querySelector("legend")!.textContent!.includes("Birincil"));
    assert.ok(g[1].querySelector("legend")!.textContent!.includes("Ayşe Yılmaz — PR · ayse@lavanta-ornek.com"));
    for (const group of g) {
      assert.deepEqual([...group.querySelectorAll("label")].map((l) => l.textContent), ["Kime", "CC", "Gönderme"]);
      assert.equal(new Set([...group.querySelectorAll("input")].map((i) => i.getAttribute("name"))).size, 1);
    }
    assert.match(dialogOf(container).querySelector("[data-testid='recipient-summary']")!.textContent!, /Kime: 1 · CC: 0/);
    assert.deepEqual(await axeViolations(container), []);
    choose(g[1], "to");
    choose(g[2], "cc");
    assert.match(dialogOf(container).querySelector("[data-testid='recipient-summary']")!.textContent!, /Kime: 2 · CC: 1/);
    fireEvent.click(byText(dialogOf(container), "Gönder")!);
    await tick();
    assert.deepEqual(out.log.filter((l) => l.startsWith("send")), ["send d2 to pr@lavanta-ornek.com,ayse@lavanta-ornek.com cc mert@lavanta-ornek.com"]);
    unmount();
  });

  it("no To disables send with the reason announced; nothing is sent (CB-4)", async () => {
    const { container, out, unmount } = await picker([PR, AYSE]);
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    const g = groups(container);
    choose(g[0], "cc");
    const problem = dialogOf(container).querySelector("[data-testid='recipient-problem']")!;
    assert.equal(problem.getAttribute("role"), "alert");
    assert.equal(problem.textContent, "En az bir kişiyi Kime olarak seçin.");
    const send = byText(dialogOf(container), "Gönder")! as HTMLButtonElement;
    assert.equal(send.disabled, true);
    assert.equal(send.getAttribute("aria-describedby"), "sx-problem");
    fireEvent.click(send);
    await tick();
    assert.equal(out.log.filter((l) => l.startsWith("send")).length, 0);
    choose(g[1], "to");
    assert.equal(problem.textContent, "");
    assert.equal(send.disabled, false);
    unmount();
  });

  it("changed reopens with current list: nothing sent, the choice back to its default (CB-6)", async () => {
    let calls = 0;
    const { container, out, unmount } = await picker([PR, AYSE, MERT], {
      fresh: [PR, AYSE],
      answer: () => (calls++ === 0 ? failure(409, "RECIPIENTS_CHANGED", "Alıcılar değişti; yeniden seçin. Hiçbir şey gönderilmedi.") : undefined),
    });
    fireEvent.click(byText(container, "Gmail ile gönder")!);
    choose(groups(container)[2], "cc");
    fireEvent.click(byText(dialogOf(container), "Gönder")!);
    await tick();
    await tick();
    const changed = dialogOf(container).querySelector("[data-testid='recipients-changed']")!;
    assert.equal(changed.getAttribute("role"), "alert");
    assert.match(changed.textContent!, /Alıcılar değişti; yeniden seçin\./);
    assert.match(changed.textContent!, /hiçbir şey gönderilmedi/);
    assert.deepEqual(groups(container).map(checked), ["to", "none"]);
    assert.doesNotMatch(dialogOf(container).textContent!, /mert@/);
    // no "Gönderilemedi" behind the dialog: it is not a failure of Gmail
    assert.doesNotMatch(container.querySelector("[data-testid='send-alert']")!.textContent!, /Gönderilemedi/);
    fireEvent.click(byText(dialogOf(container), "Gönder")!);
    await tick();
    assert.deepEqual(out.log.filter((l) => l.startsWith("send")), [
      "send d2 to pr@lavanta-ornek.com cc mert@lavanta-ornek.com",
      "send d2 to pr@lavanta-ornek.com",
    ]);
    assert.match(container.querySelector("[data-testid='draft-view']")!.textContent!, /Durum: Gönderildi/);
    unmount();
  });

  it("from the unknown state, a changed resend reopens the choice and sends it as a forced resend (plan A-1)", async () => {
    let calls = 0;
    const unknown = { ...APPROVED_EMAIL, sendState: "unknown" as const, sentTo: ["pr@lavanta-ornek.com"], sentCc: ["mert@lavanta-ornek.com"] };
    const { container, out, unmount } = await picker([PR, AYSE, MERT], {
      draft: unknown,
      fresh: [PR, AYSE],
      answer: () => (calls++ === 0 ? failure(409, "RECIPIENTS_CHANGED", "Alıcılar değişti; yeniden seçin. Hiçbir şey gönderilmedi.") : undefined),
    });
    fireEvent.click(byText(container, "Yine de gönder")!);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Yine de gönder")!);
    await tick();
    await tick();
    assert.match(dialogOf(container).textContent!, /Alıcılar değişti; yeniden seçin\./);
    choose(groups(container)[1], "cc");
    fireEvent.click(byText(dialogOf(container), "Gönder")!);
    await tick();
    assert.deepEqual(out.log.filter((l) => l.startsWith("send")), [
      "send d2 force",
      "send d2 force to pr@lavanta-ornek.com cc ayse@lavanta-ornek.com",
    ]);
    unmount();
  });

  it("a sent record shows To and CC apart in the draft and its line", async () => {
    const sent = sentDraft(APPROVED_EMAIL, { sentTo: ["pr@lavanta-ornek.com", "ayse@lavanta-ornek.com"], sentCc: ["mert@lavanta-ornek.com"] });
    const { container, unmount } = await picker([PR, AYSE, MERT], { draft: sent });
    assert.match(container.querySelector("[data-testid='send-sent']")!.textContent!, /Kime pr@lavanta-ornek\.com, ayse@lavanta-ornek\.com · CC mert@lavanta-ornek\.com/);
    assert.match(container.querySelector("[data-testid='draft-sent-line']")!.textContent!, /Kime pr@lavanta-ornek\.com, ayse@lavanta-ornek\.com · CC mert@lavanta-ornek\.com/);
    assert.match(container.textContent!, /kişiler sonradan silinse ya da değişse de bu kayıt değişmez/);
    unmount();
  });
});
