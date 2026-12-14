import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { Contact, DraftReply, GmailConnection } from "@bdm/shared";
import { brand, contact, failure, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach } from "./outreach-fixtures.ts";
import { APPROVED_EMAIL, connection, fakeGmail, sentDraft } from "./gmail-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findAllByTestId, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");

/* Spec 0017 (design `ReplyDraftStart`, `ReplyDraftReady`, ADR 0007): "Cevap taslağı hazırla" under a
   sent e-mail's replies; the new draft says which reply it answers and goes into the same thread. */

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

const REPLY: DraftReply = {
  tracking: "tracked",
  count: 1,
  lastFrom: "pr@lavanta-ornek.com",
  lastAt: "2026-12-11T10:05:00Z",
  auto: false,
  bounced: false,
  gmailUrl: "https://mail.google.com/mail/?authuser=ornek%40gmail.com#all/18c1",
};
const PRIMARY = contact("c1", "is@lavanta.com", true);
const REPLIER = contact("c2", "pr@lavanta-ornek.com");

async function open(
  role: "manager" | "editor" | "viewer",
  opts: { reply?: DraftReply; conn?: GmailConnection; overrides?: Record<string, unknown>; contacts?: Contact[]; remaining?: number } = {},
) {
  const d = sentDraft(APPROVED_EMAIL, { reply: opts.reply ?? REPLY });
  const out = fakeOutreach([d], { remaining: opts.remaining }, opts.overrides ?? {});
  const people = opts.contacts ?? [PRIMARY, REPLIER];
  const b = brand("b1", "Lavanta Kozmetik", "negotiating");
  const brands = fakeApi([b], {}, { b1: people });
  const g = fakeGmail(opts.conn ?? connection());
  const events: string[] = [];
  const v = render(
    React.createElement(OutreachPanel, {
      workspace: wsOf(role), brand: b, contacts: people, onBack: noop, onBrandChanged: noop,
      onDenied: () => events.push("denied"), onOpenGmail: () => events.push("gmail"),
      api: out.api, brands: brands.api, gmail: g.api,
    }),
  );
  fireEvent.click((await findAllByTestId(v.container, "draft-row"))[0]);
  await findByTestId(v.container, "reply-section");
  await tick();
  return { ...v, out, g, events, source: d };
}

const section = (root: Element) => root.querySelector("[data-testid='reply-draft']");

describe("Reply draft (spec 0017)", () => {
  it("start, ready: language, instruction, the note; preparing is announced; the new draft says what it answers (AC-7, AC-14)", async () => {
    let release: () => void = noop;
    const { container, out, unmount, source } = await open("editor", {
      overrides: {
        replyDraft: (...args: unknown[]) =>
          new Promise((r) => {
            release = () => r((fakeOutreach([source]).api as unknown as { replyDraft: (...a: unknown[]) => unknown }).replyDraft(...args));
          }),
      },
    });
    const box = section(container)!;
    assert.match(box.textContent!, /Son cevap: pr@lavanta-ornek\.com · 11 Ara 2026 13:05/);
    assert.ok(box.querySelector("label[for='rd-lang']") && box.querySelector("select#rd-lang"));
    assert.ok(box.querySelector("label[for='rd-ins']") && box.querySelector("input#rd-ins"));
    assert.match(box.textContent!, /Cevabın metni Gmail'den o anda okunur ve AI'a adı ve e-posta adresi çıkarılarak gider; panelde saklanmaz\. Günlük taslak hakkından düşer \(27 kaldı\)\./);
    const button = byText(box, "Cevap taslağı hazırla")!;
    assert.equal(button.getAttribute("type"), "submit"); // the keyboard path: a real form
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.change(box.querySelector("#rd-lang")!, { target: { value: "en" } });
    fireEvent.change(box.querySelector("#rd-ins")!, { target: { value: " Tarihleri teyit et. " } });
    fireEvent.submit(box.querySelector("form")!);
    await tick();
    assert.equal(section(container)!.querySelector("[role='status']")!.textContent, "Cevap taslağı hazırlanıyor… Bu birkaç saniye sürebilir.");
    assert.equal(byText(container, "Cevap taslağı hazırla"), undefined); // never twice at once
    assert.equal(document.activeElement, section(container)!.querySelector("[role='status']")); // VERIFY r1 UI-2
    await act(async () => release());
    await tick();
    void out;
    assert.equal(container.querySelector("[data-testid='reply-ready']")?.textContent, "Cevap taslağı hazır.");
    assert.equal(container.querySelector("[data-testid='reply-ready']")?.getAttribute("role"), "status");
    assert.equal(document.activeElement, container.querySelector("[data-testid='reply-ready']")); // VERIFY r1 UI-2
    const view = container.querySelector("[data-testid='draft-view']")!;
    assert.match(view.querySelector("[data-testid='reply-of']")!.textContent!, /^Cevaba yanıt · 11 Ara 2026 13:05$/);
    assert.equal((view.querySelector("#dd-subject") as HTMLInputElement).value, "Re: Yaz koleksiyonu için iş birliği");
    assert.equal(view.querySelector("[data-testid='reply-truncated']"), null);
    assert.match(view.querySelector("[data-testid='reply-footnote']")!.textContent!, /bu yazışmanın içine cevap olarak gider\. Alıcı: cevabı yazan pr@lavanta-ornek\.com \(markanın kişisi\)\./);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("'Cevap taslağı hazır.' takes the keyboard once; the list arriving later never takes it back (review r5 F-1)", async () => {
    const lister = fakeOutreach([sentDraft(APPROVED_EMAIL, { reply: REPLY })]).api as unknown as { list: (...a: unknown[]) => Promise<unknown> };
    let hold = false;
    let releaseList: () => void = noop;
    const { container, unmount } = await open("editor", {
      overrides: {
        list: (...a: unknown[]) =>
          hold ? new Promise((r) => { releaseList = () => r(lister.list(...a)); }) : lister.list(...a),
      },
    });
    hold = true;
    fireEvent.click(byText(container, "Cevap taslağı hazırla")!);
    await tick();
    assert.equal(document.activeElement, container.querySelector("[data-testid='reply-ready']"));
    const subject = container.querySelector("#dd-subject") as HTMLInputElement;
    subject.focus();
    await act(async () => releaseList()); // the panel draws again with the new list
    await tick();
    assert.equal(document.activeElement, subject);
    unmount();
  });

  it("the request carries the chosen language and instruction; a long reply's cut is noted (R-13)", async () => {
    const { container, out, unmount } = await open("manager", {
      overrides: {},
    });
    const real = (out.api as unknown as { replyDraft: (...a: unknown[]) => Promise<{ ok: true; data: { truncated: boolean } }> }).replyDraft;
    (out.api as unknown as { replyDraft: unknown }).replyDraft = async (...a: unknown[]) => {
      const res = await real(...a);
      return { ...res, data: { ...res.data, truncated: true } };
    };
    fireEvent.change(container.querySelector("#rd-ins")!, { target: { value: "Kibar ol" } });
    fireEvent.click(byText(container, "Cevap taslağı hazırla")!);
    await tick();
    assert.ok(out.log.includes(`replyDraft d2 ${JSON.stringify({ language: "tr", instruction: "Kibar ol" })}`), out.log.join("|"));
    assert.equal(container.querySelector("[data-testid='reply-truncated']")?.textContent, "Cevabın metni uzundu; AI'a ilk 5000 karakteri gitti.");
    unmount();
  });

  it("reconnect for reply draft: a headers-only connection shows Yeniden bağla, tracking stays (AC-11)", async () => {
    const conn = connection({ textReadGranted: false });
    const m = await open("manager", { conn });
    const box = section(m.container)!;
    assert.equal(box.querySelector("[role='status']")!.textContent, "Cevap taslağı için Gmail'i yeniden bağlayın.");
    assert.match(box.textContent!, /Bağlantı cevabın metnini okuma iznine sahip değil\. Cevap takibi çalışmaya devam ediyor\./);
    assert.equal(byText(m.container, "Cevap taslağı hazırla"), undefined);
    assert.ok(m.container.querySelector("[data-testid='reply-from']")); // 0016's reply section is still there
    fireEvent.click(byText(box, "Yeniden bağla")!);
    assert.deepEqual(m.events, ["gmail"]);
    assert.deepEqual(await axeViolations(m.container), []);
    m.unmount();
    const e = await open("editor", { conn });
    assert.equal(byText(section(e.container)!, "Yeniden bağla"), undefined);
    assert.match(section(e.container)!.textContent!, /Gmail'i şirketin Yöneticisi bağlar\./);
    e.unmount();
  });

  it("failures: only automatic, reply gone, AI, daily limit, read permission withdrawn — no draft opens (AC-12)", async () => {
    const auto = await open("editor", { reply: { ...REPLY, auto: true } });
    assert.equal(section(auto.container)!.textContent, "Yalnızca otomatik yanıt var; yanıtlanacak bir cevap yok.");
    assert.equal(byText(auto.container, "Cevap taslağı hazırla"), undefined);
    auto.unmount();

    let answer: unknown = failure(404, "REPLY_NOT_FOUND", "Cevap Gmail'de bulunamadı (silinmiş olabilir). Hak düşmedi.");
    let calls = 0;
    const v = await open("editor", { overrides: { replyDraft: async () => { calls += 1; return answer; } } });
    const press = async () => {
      fireEvent.click(byText(v.container, "Cevap taslağı hazırla")!);
      await tick();
    };
    await press();
    const alert = () => v.container.querySelector("[data-testid='reply-draft-failure']")!;
    assert.equal(alert().getAttribute("role"), "alert");
    assert.equal(alert().textContent, "Cevap Gmail'de bulunamadı (silinmiş olabilir). Hak düşmedi.");
    assert.equal(document.activeElement, alert()); // VERIFY r1 UI-2: the keyboard is on the refusal, not the page's top
    assert.deepEqual(v.events, []); // a 404 about the reply is not a lost brand or role
    assert.equal(v.container.querySelector("[data-testid='reply-ready']"), null);
    answer = failure(504, "AI_TIMEOUT", "Taslak hazırlanamadı.");
    await press();
    assert.match(alert().textContent!, /^AI şu an yanıt vermedi\. Hak düşmedi\.Tekrar dene$/);
    fireEvent.click(byText(alert(), "Tekrar dene")!);
    await tick();
    assert.equal(calls, 3);
    answer = failure(409, "REPLY_ONLY_AUTO", "Yalnızca otomatik yanıt var; yanıtlanacak bir cevap yok. Hak düşmedi.");
    await press();
    assert.equal(alert().textContent, "Yalnızca otomatik yanıt var; yanıtlanacak bir cevap yok. Hak düşmedi.");
    answer = failure(429, "DAILY_LIMIT_REACHED", "Bugünkü taslak hakkı doldu.");
    await press();
    assert.equal(alert().textContent, "Bugünkü 30 taslak hakkı doldu. Yarın 00:00'da yenilenir.");
    assert.equal(byText(v.container, "Cevap taslağı hazırla")!.getAttribute("aria-disabled"), "true");
    await press();
    assert.equal(calls, 5); // a full day sends nothing more
    assert.deepEqual(await axeViolations(v.container), []);
    v.unmount();

    // Google withdrew the permission: the connection is read again and the reconnect state shows
    const w = await open("editor", {
      overrides: { replyDraft: async () => failure(409, "GMAIL_READ_NOT_GRANTED", "Cevap taslağı için Gmail'i yeniden bağlayın.") },
    });
    (w.g.api as unknown as { get: unknown }).get = async () => ({ ok: true, data: { connection: connection({ textReadGranted: false }) } });
    fireEvent.click(byText(w.container, "Cevap taslağı hazırla")!);
    await tick();
    await tick();
    assert.equal(section(w.container)!.querySelector("[role='status']")!.textContent, "Cevap taslağı için Gmail'i yeniden bağlayın.");
    w.unmount();
  });

  it("viewer has no control; no reply, no control (AC-13)", async () => {
    const v = await open("viewer");
    assert.equal(section(v.container), null);
    assert.equal(byText(v.container, "Cevap taslağı hazırla"), undefined);
    v.unmount();
    const none = await open("editor", { reply: { ...REPLY, count: 0, lastFrom: null, lastAt: null } });
    assert.equal(section(none.container), null);
    none.unmount();
  });

  it("send: the replier is the To by default when a contact; otherwise the note says to add them (R-11)", async () => {
    const reply = sentDraft(APPROVED_EMAIL, { id: "r1", subject: "Re: Yaz koleksiyonu için iş birliği", sendState: null, sentBy: null, sentAt: null, sentTo: [], replyOf: { draftId: "d2", at: REPLY.lastAt, from: REPLY.lastFrom }, reply: null });
    const out = fakeOutreach([reply]);
    const b = brand("b1", "Lavanta Kozmetik", "negotiating");
    const people = [PRIMARY, REPLIER];
    const v = render(
      React.createElement(OutreachPanel, {
        workspace: wsOf("manager"), brand: b, contacts: people, onBack: noop, onBrandChanged: noop, onDenied: noop,
        api: out.api, brands: fakeApi([b], {}, { b1: people }).api, gmail: fakeGmail(connection()).api,
      }),
    );
    fireEvent.click((await findAllByTestId(v.container, "draft-row"))[0]);
    await findByTestId(v.container, "draft-view");
    await tick();
    fireEvent.click(byText(v.container, "Gmail ile gönder")!);
    const groups = [...v.container.querySelectorAll("[role='dialog'] [data-testid='recipient']")];
    const checked = (g: Element) => (g.querySelector("input:checked") as HTMLInputElement).value;
    assert.deepEqual(groups.map(checked), ["none", "to"]); // the replier, not the primary contact
    v.unmount();
    // the replier is not a contact: the primary stays To, and the note says so
    const other = render(
      React.createElement(OutreachPanel, {
        workspace: wsOf("manager"), brand: b, contacts: [PRIMARY], onBack: noop, onBrandChanged: noop, onDenied: noop,
        api: fakeOutreach([reply]).api, brands: fakeApi([b], {}, { b1: [PRIMARY] }).api, gmail: fakeGmail(connection()).api,
      }),
    );
    fireEvent.click((await findAllByTestId(other.container, "draft-row"))[0]);
    await findByTestId(other.container, "draft-view");
    await tick();
    assert.match(other.container.querySelector("[data-testid='reply-footnote']")!.textContent!, /Cevabı yazan pr@lavanta-ornek\.com markanın kişisi değil; Kime olarak seçmek için önce kişi olarak ekleyin\./);
    fireEvent.click(byText(other.container, "Gmail ile gönder")!);
    const only = [...other.container.querySelectorAll("[role='dialog'] [data-testid='recipient']")];
    assert.deepEqual(only.map(checked), ["to"]);
    other.unmount();
  });
});
