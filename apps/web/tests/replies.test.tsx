import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { DraftReply } from "@bdm/shared";
import { brand, contact, failure, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach } from "./outreach-fixtures.ts";
import { APPROVED_EMAIL, connection, fakeGmail, sentDraft } from "./gmail-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findAllByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { BrandsPanel } = await import("../src/components/brands/brands-panel.tsx");
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");
const { ReplySection } = await import("../src/components/outreach/reply-section.tsx");

/* Spec 0016 (design "Spec 0016 — gelen cevaplar"): the reply badge and check on the Markalar list,
   the reply section of a sent draft and its Görüşülüyor suggestion. */

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

const REPLY: DraftReply = {
  tracking: "tracked",
  count: 2,
  lastFrom: "pr@lavanta-ornek.com",
  lastAt: "2026-12-11T10:05:00Z",
  auto: false,
  bounced: false,
  gmailUrl: "https://mail.google.com/mail/?authuser=ornek%40gmail.com#all/18c1",
};

function brandsWith() {
  const replied = brand("b1", "Lavanta Kozmetik", "contacted", { lastReplyAt: "2026-12-11T10:05:00Z" });
  const quiet = brand("b2", "Ege Tekstil", "contacted");
  return fakeApi([replied, quiet]);
}

async function listPanel(role: "manager" | "editor" | "viewer", gmailOverrides: Record<string, unknown> = {}, conn = connection()) {
  const brands = brandsWith();
  const g = fakeGmail(conn, gmailOverrides);
  const v = render(React.createElement(BrandsPanel, { workspace: wsOf(role), api: brands.api, gmail: g.api }));
  await findAllByTestId(v.container, "brand-row");
  await tick();
  return { ...v, brands, g };
}

describe("Replies on the Markalar list (spec 0016)", () => {
  it("badge and reply section: an editor's opening checks once; the replied brand has the badge (AC-1, AC-10)", async () => {
    const { container, g, brands, unmount } = await listPanel("editor");
    assert.deepEqual(g.log.filter((l) => l === "checkReplies"), ["checkReplies"]);
    assert.ok(brands.log.filter((l) => l === "list").length >= 2, "a finished check reloads the list");
    const rows = [...container.querySelectorAll("[data-testid='brand-row']")];
    assert.match(rows[0].querySelector("[data-testid='reply-badge']")!.textContent!, /^Cevap geldi · /);
    assert.equal(rows[1].querySelector("[data-testid='reply-badge']"), null);
    const bar = container.querySelector("[data-testid='replies-bar']")!;
    assert.match(bar.querySelector("[role='status']")!.textContent!, /1 markadan cevap geldi\. Son kontrol: /);
    assert.ok(byText(bar, "Cevapları kontrol et"));
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(byText(bar, "Cevapları kontrol et")!);
    await tick();
    assert.equal(g.log.filter((l) => l === "checkReplies").length, 2);
    unmount();
  });

  it("checking is announced and the button cannot start a second check", async () => {
    let release: () => void = noop;
    const slow = () => new Promise((r) => { release = () => r({ ok: true, data: { repliesCheckedAt: null, throttled: false } }); });
    const { container, unmount } = await listPanel("manager", { checkReplies: slow });
    const bar = container.querySelector("[data-testid='replies-bar']")!;
    assert.equal(bar.querySelector("[role='status']")!.textContent, "Cevaplar kontrol ediliyor…");
    assert.equal(bar.querySelector("[data-testid='replies-check']")!.getAttribute("aria-disabled"), "true");
    release();
    await tick();
    unmount();
  });

  it("viewer has no check control and starts no check; the last check shows (AC-8)", async () => {
    const { container, g, unmount } = await listPanel("viewer", {}, connection({ repliesCheckedAt: "2026-12-11T11:32:00Z" }));
    assert.equal(g.log.includes("checkReplies"), false);
    const bar = container.querySelector("[data-testid='replies-bar']")!;
    assert.equal(bar.querySelector("[data-testid='replies-check']"), null);
    assert.match(bar.textContent!, /Son kontrol: /);
    assert.ok(container.querySelector("[data-testid='reply-badge']"));
    unmount();
  });

  it("reconnect to see replies: no read permission — no check; a manager gets Yeniden bağla, an editor the reason (AC-6)", async () => {
    const m = await listPanel("manager", {}, connection({ readGranted: false }));
    assert.equal(m.g.log.includes("checkReplies"), false);
    const bar = m.container.querySelector("[data-testid='replies-bar']")!;
    assert.match(bar.textContent!, /Cevapları görmek için Gmail'i yeniden bağlayın\./);
    fireEvent.click(byText(bar, "Yeniden bağla")!);
    await findByTestId(m.container, "gmail-connection");
    m.unmount();
    const e = await listPanel("editor", {}, connection({ readGranted: false }));
    const eb = e.container.querySelector("[data-testid='replies-bar']")!;
    assert.match(eb.textContent!, /Gmail'i şirketin Yöneticisi bağlar\./);
    assert.equal(byText(eb, "Yeniden bağla"), undefined);
    e.unmount();
  });

  it("a failed check says so with Tekrar dene; a broken connection keeps the last state (AC-7)", async () => {
    let n = 0;
    const flaky = async () => {
      n += 1;
      return n === 1
        ? failure(502, "REPLIES_CHECK_FAILED", "Cevaplar kontrol edilemedi. Son bilinen durum gösteriliyor; tekrar deneyin.")
        : { ok: true, data: { repliesCheckedAt: "2026-12-11T11:40:00Z", throttled: false } };
    };
    const { container, unmount } = await listPanel("editor", { checkReplies: flaky });
    const alert = container.querySelector("[data-testid='replies-bar'] [role='alert']")!;
    assert.match(alert.textContent!, /Cevaplar kontrol edilemedi\./);
    assert.ok(container.querySelector("[data-testid='reply-badge']"), "the last known badges stay");
    fireEvent.click(byText(container, "Tekrar dene")!);
    await tick();
    assert.equal(n, 2);
    assert.equal(container.querySelector("[data-testid='replies-bar'] [role='alert']"), null);
    unmount();
    const broken = await listPanel("manager", {}, connection({ status: "broken" }));
    assert.equal(broken.g.log.includes("checkReplies"), false);
    assert.match(broken.container.querySelector("[data-testid='replies-bar']")!.textContent!, /Gmail bağlantısı koptu; cevaplar kontrol edilemiyor\./);
    broken.unmount();
  });
});

function section(reply: DraftReply, o: { stage?: "candidate" | "contacted" | "negotiating"; canWrite?: boolean; onAccept?: () => void } = {}) {
  return render(
    React.createElement(ReplySection, {
      reply,
      checkedAt: "2026-12-11T11:32:00Z",
      brandName: "Lavanta Kozmetik",
      stage: o.stage ?? "contacted",
      canWrite: o.canWrite ?? true,
      stageSaving: false,
      onAcceptStage: o.onAccept ?? noop,
    }),
  );
}

describe("Reply section of a sent draft (spec 0016)", () => {
  it("cevap var: count, latest address and time, Gmail link in a new tab; no text (AC-1, AC-3)", async () => {
    const { container, unmount } = section(REPLY);
    const s = container.querySelector("[data-testid='reply-section']")!;
    assert.match(s.textContent!, /2 cevap/);
    assert.equal(s.querySelector("[data-testid='reply-from']")!.textContent, "pr@lavanta-ornek.com");
    assert.equal(s.querySelector("time")!.getAttribute("dateTime"), REPLY.lastAt);
    const link = s.querySelector("a")!;
    assert.equal(link.getAttribute("href"), REPLY.gmailUrl);
    assert.equal(link.getAttribute("target"), "_blank");
    assert.match(link.getAttribute("rel")!, /noopener/);
    assert.match(link.textContent!, /yeni sekmede açılır/);
    assert.match(s.textContent!, /Cevabın metni panelde gösterilmez/);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("no reply yet with last check; tracking states (AC-2, AC-4)", () => {
    const none = section({ ...REPLY, count: 0, lastFrom: null, lastAt: null });
    assert.match(none.container.textContent!, /Henüz cevap yok\./);
    assert.match(none.container.textContent!, /Son kontrol: /);
    none.unmount();
    const auto = section({ ...REPLY, count: 1, auto: true });
    assert.match(auto.container.textContent!, /Otomatik yanıt/);
    auto.unmount();
    const bounced = section({ ...REPLY, count: 0, lastFrom: null, lastAt: null, bounced: true });
    assert.match(bounced.container.textContent!, /Teslim edilemedi/);
    assert.match(bounced.container.textContent!, /Alıcı adresini kişiler bölümünde kontrol edin\./);
    bounced.unmount();
    const untracked = section({ ...REPLY, tracking: "untracked", count: 0, lastFrom: null, lastAt: null, gmailUrl: null });
    assert.match(untracked.container.textContent!, /Cevap izlenmiyor\./);
    assert.equal(untracked.container.querySelector("a"), null);
    untracked.unmount();
    const expired = section({ ...REPLY, tracking: "expired", count: 0, lastFrom: null, lastAt: null });
    assert.match(expired.container.textContent!, /İzleme süresi doldu\./);
    assert.match(expired.container.textContent!, /Son durum: henüz cevap yok\./);
    expired.unmount();
    const other = section({ ...REPLY, tracking: "other_account" });
    assert.match(other.container.textContent!, /Gönderen hesap artık bağlı değil/);
    assert.match(other.container.textContent!, /2 cevap/);
    other.unmount();
  });

  it("stage suggestion only for a real reply at Aday or İletişime geçildi, and only for writers (AC-5)", () => {
    let accepted = 0;
    const s = section(REPLY, { onAccept: () => (accepted += 1) });
    const box = s.container.querySelector("[data-testid='reply-stage-suggestion']")!;
    assert.match(box.textContent!, /Lavanta Kozmetik cevap verdi\. Aşama şu an İletişime geçildi\./);
    fireEvent.click(byText(box, "Aşamayı Görüşülüyor yap")!);
    assert.equal(accepted, 1);
    fireEvent.click(byText(box, "Şimdi değil")!);
    assert.equal(s.container.querySelector("[data-testid='reply-stage-suggestion']"), null);
    s.unmount();
    for (const [reply, o] of [
      [{ ...REPLY, auto: true }, {}],
      [REPLY, { stage: "negotiating" as const }],
      [REPLY, { canWrite: false }],
      [{ ...REPLY, count: 0, lastFrom: null, lastAt: null }, {}],
    ] as const) {
      const v = section(reply, o);
      assert.equal(v.container.querySelector("[data-testid='reply-stage-suggestion']"), null);
      v.unmount();
    }
  });

  it("stage suggestion applies 0012 change: Görüşülüyor through the stage request", async () => {
    const d = sentDraft(APPROVED_EMAIL, { reply: REPLY });
    const out = fakeOutreach([d]);
    const b = brand("b1", "Lavanta Kozmetik", "contacted");
    const brands = fakeApi([b], {}, { b1: [contact("c1", "is@lavanta.com", true)] });
    const g = fakeGmail(connection({ repliesCheckedAt: "2026-12-11T11:32:00Z" }));
    const v = render(
      React.createElement(OutreachPanel, {
        workspace: wsOf("editor"), brand: b, contacts: [contact("c1", "is@lavanta.com", true)], onBack: noop, onBrandChanged: noop,
        onDenied: noop, api: out.api, brands: brands.api, gmail: g.api,
      }),
    );
    const rows = await findAllByTestId(v.container, "draft-row");
    fireEvent.click(rows[0]);
    await findByTestId(v.container, "reply-section");
    await tick();
    fireEvent.click(byText(v.container, "Aşamayı Görüşülüyor yap")!);
    await tick();
    assert.ok(brands.log.includes("stage b1 contacted->negotiating"), brands.log.join("|"));
    assert.equal(v.container.querySelector("[data-testid='reply-stage-suggestion']"), null);
    v.unmount();
  });
});

describe("Reply section per draft (spec 0016 review round 1 I-3a)", () => {
  it("'Şimdi değil' on one sent draft does not hide the suggestion on another", async () => {
    const first = sentDraft(APPROVED_EMAIL, { reply: REPLY });
    const second = sentDraft({ ...APPROVED_EMAIL, id: "d3" }, { reply: REPLY });
    const out = fakeOutreach([first, second]);
    const b = brand("b1", "Lavanta Kozmetik", "contacted");
    const people = [contact("c1", "is@lavanta.com", true)];
    const brands = fakeApi([b], {}, { b1: people });
    const g = fakeGmail(connection());
    const v = render(
      React.createElement(OutreachPanel, {
        workspace: wsOf("editor"), brand: b, contacts: people, onBack: noop, onBrandChanged: noop,
        onDenied: noop, api: out.api, brands: brands.api, gmail: g.api,
      }),
    );
    const rows = await findAllByTestId(v.container, "draft-row");
    fireEvent.click(rows[0]);
    const box = await findByTestId(v.container, "reply-stage-suggestion");
    fireEvent.click(byText(box, "Şimdi değil")!);
    assert.equal(v.container.querySelector("[data-testid='reply-stage-suggestion']"), null);
    fireEvent.click((await findAllByTestId(v.container, "draft-row"))[1]);
    await tick();
    await findByTestId(v.container, "reply-stage-suggestion");
    v.unmount();
  });
});

describe("Reply badge on the phone list (spec 0016 VERIFY round 1 F-5)", () => {
  it("the phone-width card list carries the same badge as the table (single column)", async () => {
    const { container, unmount } = await listPanel("viewer");
    const cards = [...container.querySelectorAll(".bdm-brand-cards li")];
    assert.equal(cards.length, 2);
    assert.match(cards[0].querySelector("[data-testid='reply-badge']")!.textContent!, /^Cevap geldi · /);
    assert.equal(cards[1].querySelector("[data-testid='reply-badge']"), null);
    unmount();
  });
});
