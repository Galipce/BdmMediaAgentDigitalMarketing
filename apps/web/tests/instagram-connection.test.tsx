import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { wsOf } from "./brands-fixtures.ts";
import { IG_NOT_LINKED, fakeCreator, igConnection } from "./creator-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { CreatorPanel } = await import("../src/components/creator/creator-panel.tsx");
const { yearSuffix } = await import("../src/components/creator/instagram-connection.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const NOW = () => new Date("2026-12-15T12:00:00Z");

async function screen(role: "manager" | "editor" | "viewer", start = igConnection(), extra: Record<string, unknown> = {}, overrides: Record<string, unknown> = {}) {
  const f = fakeCreator(start, undefined, overrides);
  const went: string[] = [];
  const v = render(
    React.createElement(CreatorPanel, {
      workspace: wsOf(role),
      onDenied: noop,
      igApi: f.igApi,
      analysisApi: f.analysisApi,
      navigate: (u: string) => went.push(u),
      now: NOW,
      ...extra,
    }),
  );
  await findByTestId(v.container, "ig-connection");
  await tick();
  return { ...v, f, went };
}

describe("Instagram connection (spec 0018)", () => {
  it("not linked, manager: the two permissions, then Instagram's own page (AC-1, AC-10)", async () => {
    const { container, f, went, unmount } = await screen("manager", IG_NOT_LINKED);
    const text = container.textContent!;
    assert.match(text, /Instagram hesabını bağlayın/);
    assert.match(text, /Profili ve gönderileri okuma/);
    assert.match(text, /Hesap istatistiklerini okuma/);
    assert.match(text, /Paylaşım, yorum ve mesaj izni istenmez/);
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.click(button(container, "Instagram'ı bağla")!);
    await tick();
    assert.deepEqual(went, ["https://www.facebook.com/dialog/oauth?client_id=1&config_id=2&state=s1"]);
    assert.ok(f.log.includes("ig.connect"));
    assert.match(container.querySelector("[data-testid='ig-live']")!.textContent!, /Instagram giriş ekranına yönlendiriliyorsunuz/);
    // no analysis area until an account is linked
    assert.equal(container.querySelector("[data-testid='creator-analysis']"), null);
    unmount();
  });

  it("a consent URL that is not Instagram's is never followed", async () => {
    const { container, went, unmount } = await screen("manager", IG_NOT_LINKED, {}, {
      ig: { connect: async () => ({ ok: true, data: { authorizationUrl: "https://kotu.example/oauth" } }) },
    });
    fireEvent.click(button(container, "Instagram'ı bağla")!);
    await tick();
    assert.deepEqual(went, []);
    assert.match(container.querySelector("[data-testid='ig-alert']")!.textContent!, /Instagram giriş ekranı açılamadı/);
    unmount();
  });

  it("not linked, editor and viewer: no control, the manager connects (AC-2)", async () => {
    for (const role of ["editor", "viewer"] as const) {
      const { container, unmount } = await screen(role, IG_NOT_LINKED);
      assert.match(container.textContent!, /Instagram hesabı bağlı değil/);
      assert.match(container.textContent!, /Hesabı bu şirketin Yöneticisi bağlayabilir\./);
      assert.equal(button(container, "Instagram'ı bağla"), undefined);
      unmount();
    }
  });

  it("returns from Instagram: each result has its own text (AC-1)", async () => {
    const cases: [string, RegExp][] = [
      ["not_professional", /Bu hesap profesyonel değil\./],
      ["missing_permission", /Gerekli izinlerden biri verilmedi\..*istenen izinlerin hepsini onaylayın\./],
      ["many_accounts", /Birden fazla Instagram hesabı seçildi\..*yalnızca bir hesap seçin; hiçbir şey kaydedilmedi\./],
      ["failed", /Instagram bağlantısı tamamlanamadı\./],
    ];
    for (const [returned, text] of cases) {
      const { container, unmount } = await screen("manager", IG_NOT_LINKED, { returned });
      assert.match(container.querySelector("[data-testid='ig-alert']")!.textContent!, text);
      assert.ok(button(container, "Tekrar dene"));
      unmount();
    }
    const denied = await screen("manager", IG_NOT_LINKED, { returned: "denied" });
    assert.match(denied.container.querySelector("[data-testid='ig-live']")!.textContent!, /Bağlantı tamamlanmadı\..*Girişten vazgeçildi; hiçbir şey kaydedilmedi/);
    denied.unmount();
    const ok = await screen("manager", igConnection(), { returned: "connected" });
    assert.match(ok.container.querySelector("[data-testid='ig-live']")!.textContent!, /Instagram bağlandı\./);
    ok.unmount();
  });

  it("linked: username, linker, time; only a manager can remove (AC-2)", async () => {
    const { container, unmount } = await screen("manager");
    assert.match(container.textContent!, /@thedidivibe/);
    assert.match(container.textContent!, /Bağlayan: ayse@ornek\.com · 15 Ara 2026/);
    assert.equal(container.querySelector("[data-testid='ig-status']")!.textContent, "Durum: Bağlı");
    assert.ok(button(container, "Bağlantıyı kaldır"));
    assert.equal(container.querySelector("[data-testid='ig-expiry']"), null);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
    for (const role of ["editor", "viewer"] as const) {
      const v = await screen(role);
      assert.equal(button(v.container, "Bağlantıyı kaldır"), undefined);
      v.unmount();
    }
  });

  it("access ends in under 10 days: the warning, with Yeniden bağla for a manager (G-3)", async () => {
    const soon = igConnection({ accessExpiresAt: "2026-12-24T11:20:00Z" });
    const { container, unmount } = await screen("manager", soon);
    const warning = container.querySelector("[data-testid='ig-expiry']")!;
    assert.match(warning.textContent!, /Instagram erişimi 24 Ara 2026'da sona eriyor\./);
    assert.match(warning.textContent!, /sona eriyor\. Yeniden bağlayarak uzatın\./);
    assert.doesNotMatch(warning.textContent!, /Analizi yenileyerek/); // Revision 2: the token is never renewed
    assert.ok(button(warning, "Yeniden bağla"));
    unmount();
    const viewer = await screen("viewer", soon);
    assert.ok(viewer.container.querySelector("[data-testid='ig-expiry']"));
    assert.equal(button(viewer.container.querySelector("[data-testid='ig-expiry']")!, "Yeniden bağla"), undefined);
    viewer.unmount();
    assert.deepEqual([2026, 2027, 2030, 2040, 2100].map(yearSuffix), ["da", "de", "da", "ta", "de"]);
  });

  it("broken: the message, Yeniden bağla for a manager, a note for the others (AC-3)", async () => {
    const broken = igConnection({ status: "broken" });
    const { container, unmount } = await screen("manager", broken);
    const alert = container.querySelector("[data-testid='ig-alert']")!;
    assert.match(alert.textContent!, /Instagram bağlantısı koptu\./);
    assert.ok(button(alert, "Yeniden bağla"));
    assert.equal(container.querySelector("[data-testid='ig-status']")!.textContent, "Durum: Bağlantı koptu");
    unmount();
    const editor = await screen("editor", broken);
    assert.match(editor.container.querySelector("[data-testid='ig-alert']")!.textContent!, /Yöneticisi yeniden bağlayabilir/);
    // a broken connection cannot start an analysis
    assert.equal(button(editor.container, "Analizi başlat"), undefined);
    editor.unmount();
  });

  it("remove: a dialog that keeps the focus; Esc closes; confirming deletes both (AC-2, R-5)", async () => {
    const { container, f, unmount } = await screen("manager");
    const open = button(container, "Bağlantıyı kaldır")!;
    fireEvent.click(open);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.match(dialog.textContent!, /@thedidivibe bağlantısı ve creator analizi kalıcı olarak silinir\./);
    assert.match(dialog.textContent!, /Meta'daki erişimi Meta işletme ayarlarından ayrıca kaldırın\./); // R-4a
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement?.textContent, "Bağlantıyı kaldır");
    fireEvent.keyDown(document, { key: "Tab" });
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    assert.deepEqual(await axeViolations(container), []);
    fireEvent.keyDown(document, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.equal(document.activeElement, open);
    fireEvent.click(open);
    fireEvent.click(button(container.querySelector("[role='alertdialog']")!, "Bağlantıyı kaldır")!);
    await tick();
    await tick();
    assert.ok(f.log.includes("ig.remove"));
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.match(container.textContent!, /Instagram bağlantısı ve creator analizi silindi\./);
    assert.match(container.textContent!, /Instagram hesabını bağlayın/);
    assert.equal(document.activeElement?.id, "cxm-title");
    unmount();
  });
});
