import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { Workspace } from "@bdm/shared";
import { wsOf } from "./brands-fixtures.ts";
import { IG_NOT_LINKED, fakeCreator, igConnection } from "./creator-fixtures.ts";

/* Spec 0022: Ayarlar › Bağlı hesaplar (designs `Main`, `Connected`, `States`, `Errors`). Plan A-2: the
   connect / return / broken / expiry / remove tests of spec 0018 moved here from
   instagram-connection.test.tsx with the same or stricter asserts. */

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { MetaConnection, daysLeft } = await import("../src/components/settings/meta-connection.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const buttons = (root: Element, text: string) => [...root.querySelectorAll("button")].filter((b) => b.textContent?.trim() === text);
const button = (root: Element, text: string) => buttons(root, text)[0];
const NOW = () => new Date("2026-12-15T12:00:00Z");
const BOTH = igConnection({ pageName: "Badem Kahvaltı Evi", followers: { instagram: 18400, page: 2350 } });
const LOCAL: Workspace = { id: "b", name: "Badem Kahvaltı", kind: "local_business", description: "", role: "manager" };

async function screen(start = igConnection(), extra: Record<string, unknown> = {}, overrides: Record<string, unknown> = {}) {
  const f = fakeCreator(start, undefined, overrides);
  const went: string[] = [];
  const v = render(
    React.createElement(MetaConnection, {
      workspace: wsOf("manager"),
      onDenied: noop,
      api: f.igApi,
      navigate: (u: string) => went.push(u),
      now: NOW,
      ...extra,
    }),
  );
  await findByTestId(v.container, "meta-connection");
  await tick();
  return { ...v, f, went };
}

/* AC-11 (QA M-1): the return result and the errors are announced — the live region is a status, the
   error region an alert; reading through these helpers asserts the role every time. */
function region(c: Element, id: string, role: "status" | "alert") {
  const el = c.querySelector(`[data-testid='${id}']`)!;
  assert.equal(el.getAttribute("role"), role, id);
  return el;
}
const live = (c: Element) => region(c, "meta-live", "status").textContent!;
const alert = (c: Element) => region(c, "meta-alert", "alert");

describe("Meta connection on Settings (spec 0022)", () => {
  it("reads the counts when the screen opens (R-7, M-4)", async () => {
    const { f, unmount } = await screen(BOTH);
    assert.deepEqual(f.log, ["ig.get.counts"]);
    unmount();
  });

  it("not linked: the read-only permissions, then Meta's own page (AC-1, moved from 0018)", async () => {
    const { container, f, went, unmount } = await screen(IG_NOT_LINKED);
    const text = container.textContent!;
    assert.match(text, /Meta hesabını bağlayın/);
    assert.match(text, /Instagram profilini, gönderileri ve istatistikleri okuma/);
    assert.match(text, /Facebook sayfalarını listeleme ve sayfanın temel bilgisini okuma/);
    assert.match(text, /Paylaşım, yorum, mesaj ve reklam izni istenmez\./);
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(button(container, "Meta hesabını bağla")!);
    await tick();
    assert.deepEqual(went, ["https://www.facebook.com/dialog/oauth?client_id=1&config_id=2&state=s1"]);
    assert.ok(f.log.includes("ig.connect"));
    assert.match(live(container), /Meta giriş ekranına yönlendiriliyorsunuz/);
    assert.equal(button(container, "Yönlendiriliyor…")!.getAttribute("aria-busy"), "true");
    unmount();
  });

  it("a consent URL that is not Meta's is never followed (moved from 0018)", async () => {
    const { container, went, unmount } = await screen(IG_NOT_LINKED, {}, {
      ig: { connect: async () => ({ ok: true, data: { authorizationUrl: "https://kotu.example/oauth" } }) },
    });
    fireEvent.click(button(container, "Meta hesabını bağla")!);
    await tick();
    assert.deepEqual(went, []);
    assert.match(alert(container).textContent!, /Meta giriş ekranı açılamadı/);
    unmount();
  });

  it("connected with both: username, page, two counts, linker and time (AC-1)", async () => {
    const { container, unmount } = await screen(BOTH);
    const ig = container.querySelector("[data-testid='meta-instagram']")!.textContent!;
    const page = container.querySelector("[data-testid='meta-page']")!.textContent!;
    assert.match(ig, /@thedidivibe/);
    assert.match(ig, /18\.400 takipçi/);
    assert.match(page, /Badem Kahvaltı Evi/);
    assert.match(page, /2\.350 takipçi/);
    assert.match(container.textContent!, /Bağlayan: ayse@ornek\.com · 15 Ara 2026/);
    assert.equal(container.querySelector("[data-testid='meta-status']")!.textContent, "Durum: Bağlı");
    assert.ok(button(container, "Kaldır"));
    assert.equal(container.querySelector("[data-testid='meta-expiry']"), null);
    assert.equal(container.querySelector("[data-testid='meta-counts']"), null);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("only an account, only a page: the missing one says how to add it (AC-1, AC-3)", async () => {
    const old = await screen(igConnection({ followers: { instagram: 18400, page: null } }));
    const page = old.container.querySelector("[data-testid='meta-page']")!;
    assert.match(page.textContent!, /Bağlı değil\. Eklemek için Meta hesabını yeniden bağlayın\./);
    fireEvent.click(button(page, "Yeniden bağla")!);
    await tick();
    assert.equal(old.went.length, 1);
    old.unmount();
    const pageOnly = await screen(igConnection({ username: null, pageName: "Badem Kahvaltı Evi", followers: { instagram: null, page: 2350 } }));
    assert.match(pageOnly.container.querySelector("[data-testid='meta-instagram']")!.textContent!, /Bağlı değil\./);
    assert.match(pageOnly.container.querySelector("[data-testid='meta-page']")!.textContent!, /2\.350 takipçi/);
    pageOnly.unmount();
  });

  it("counts not read: dashes and the note; the connection stays (AC-6)", async () => {
    const { container, unmount } = await screen({ ...BOTH, followers: { instagram: null, page: null }, countsUnavailable: true });
    assert.match(container.querySelector("[data-testid='meta-instagram']")!.textContent!, /— takipçi/);
    assert.match(container.querySelector("[data-testid='meta-page']")!.textContent!, /— takipçi/);
    assert.match(region(container, "meta-counts", "status").textContent!, /Meta'ya şu an ulaşılamıyor; takipçi sayıları gösterilemiyor\. Bağlantı etkilenmedi\./);
    assert.equal(container.querySelector("[data-testid='meta-status']")!.textContent, "Durum: Bağlı");
    unmount();
  });

  it("returns from Meta: each result has its own text and a retry (R-12, moved from 0018)", async () => {
    const cases: [string, RegExp][] = [
      ["not_professional", /Instagram hesabı profesyonel değil\..*profesyonel hesaba geçip yeniden deneyin\./],
      ["many_accounts", /Birden fazla hesap ya da sayfa seçildi\..*yalnızca bir Instagram hesabı ve bir Facebook sayfası seçin\./],
      ["none_selected", /Hesap ya da sayfa seçilmedi\..*en az birini seçin\./],
      ["account_elsewhere", /Bu hesap başka bir şirkete bağlı\..*yalnızca bir şirkete bağlanabilir\./],
      ["missing_permission", /Gerekli izin verilmedi\..*okuma izinlerini onaylayıp yeniden deneyin\./],
      ["permission_not_allowed", /İzin listesi dışında izin verildi\..*bağlantı kaydedilmedi\./],
      ["busy", /Meta şu an yanıt vermiyor\..*Biraz sonra yeniden deneyin\./],
      ["failed", /Meta bağlantısı tamamlanamadı\..*hiçbir şey saklanmadı/],
    ];
    for (const [returned, text] of cases) {
      let shown = 0;
      const { container, went, unmount } = await screen(IG_NOT_LINKED, { returned, onReturnShown: () => shown++ });
      assert.match(alert(container).textContent!, text, returned);
      assert.equal(shown, 1);
      fireEvent.click(button(alert(container), "Yeniden dene")!);
      await tick();
      assert.equal(went.length, 1, returned);
      unmount();
    }
    const denied = await screen(IG_NOT_LINKED, { returned: "denied" });
    assert.match(live(denied.container), /Girişten vazgeçildi; hiçbir şey kaydedilmedi\./);
    assert.equal(alert(denied.container).textContent, "");
    denied.unmount();
    const ok = await screen(BOTH, { returned: "connected" });
    assert.match(live(ok.container), /Meta hesabı bağlandı\./);
    ok.unmount();
  });

  it("access ends in under 10 days: the warning with Yeniden bağla (R-6, moved from 0018)", async () => {
    const soon = igConnection({ accessExpiresAt: "2026-12-20T11:20:00Z" });
    const { container, went, unmount } = await screen(soon);
    const warning = region(container, "meta-expiry", "status");
    assert.match(warning.textContent!, /Meta erişimi 5 gün sonra sona eriyor\. Süre dolmadan yeniden bağlayın\./);
    assert.doesNotMatch(warning.textContent!, /Analizi yenileyerek/); // the token is never renewed
    fireEvent.click(button(warning, "Yeniden bağla")!);
    await tick();
    assert.equal(went.length, 1);
    unmount();
    assert.equal(daysLeft("2026-12-25T11:59:00Z", NOW()), 10);
    assert.equal(daysLeft("2026-12-15T12:00:01Z", NOW()), 1);
  });

  it("broken: the message and Yeniden bağla (AC-7, moved from 0018)", async () => {
    const { container, went, unmount } = await screen(igConnection({ status: "broken" }));
    assert.match(alert(container).textContent!, /Meta bağlantısı koptu\. Erişim süresi doldu ya da izin Meta'dan geri alındı\./);
    assert.equal(container.querySelector("[data-testid='meta-status']")!.textContent, "Durum: Bağlantı koptu");
    fireEvent.click(button(alert(container), "Yeniden bağla")!);
    await tick();
    assert.equal(went.length, 1);
    unmount();
  });

  it("remove: a dialog that keeps the focus; Esc closes; confirming deletes it (AC-8, moved from 0018)", async () => {
    const { container, f, unmount } = await screen(BOTH);
    const open = button(container, "Kaldır")!;
    fireEvent.click(open);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.match(dialog.textContent!, /Meta bağlantısı kaldırılsın mı\?/);
    assert.match(dialog.textContent!, /@thedidivibe ve Badem Kahvaltı Evi erişimi bu şirketten kalıcı olarak silinir\. Creator analizi de silinir\./);
    assert.match(dialog.textContent!, /Meta'daki erişimi Meta işletme ayarlarından ayrıca kaldırın\./); // R-8
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement?.textContent, "Kaldır");
    assert.ok(dialog.contains(document.activeElement));
    fireEvent.keyDown(document, { key: "Tab" });
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.keyDown(document, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.equal(document.activeElement, open);
    fireEvent.click(open);
    fireEvent.click(button(container.querySelector("[role='alertdialog']")!, "Kaldır")!);
    await tick();
    await tick();
    assert.ok(f.log.includes("ig.remove"));
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.match(live(container), /Meta bağlantısı silindi\./);
    assert.match(container.textContent!, /Meta hesabını bağlayın/);
    assert.equal(document.activeElement?.id, "meta-title");
    unmount();
  });

  it("a local business: no creator analysis in the removal text (AC-2, R-8)", async () => {
    const { container, unmount } = await screen(BOTH, { workspace: LOCAL });
    fireEvent.click(button(container, "Kaldır")!);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.match(dialog.textContent!, /erişimi bu şirketten kalıcı olarak silinir\./);
    assert.doesNotMatch(dialog.textContent!, /Creator analizi/);
    unmount();
  });

  it("the card is one column at 390 px (AC-11)", async () => {
    const { container, unmount } = await screen(BOTH);
    const css = container.querySelector("style")!.textContent!;
    assert.match(css, /@media \(max-width: 640px\)\{\.meta-tiles\{grid-template-columns:minmax\(0,1fr\)\}\}/);
    assert.ok(container.querySelector(".meta-tiles"));
    unmount();
  });
});
