import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { wsOf } from "./brands-fixtures.ts";
import { IG_NOT_LINKED, fakeCreator, igConnection } from "./creator-fixtures.ts";

/* Spec 0018 R-4 / spec 0022 R-11: the connection's state on Creator x Marka (design `States` 6).
   Connecting, the return texts, reconnecting and removing moved to Ayarlar › Bağlı hesaplar
   (tests/meta-connection.test.tsx, plan 0022 A-2); here every role sees the state. */

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { CreatorPanel } = await import("../src/components/creator/creator-panel.tsx");
const { yearSuffix } = await import("../src/components/creator/instagram-connection.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const NOW = () => new Date("2026-12-15T12:00:00Z");
const SETTINGS = "Ayarlar › Bağlı hesaplar";

async function screen(role: "manager" | "editor" | "viewer", start = igConnection(), extra: Record<string, unknown> = {}) {
  const f = fakeCreator(start);
  const opened: string[] = [];
  const v = render(
    React.createElement(CreatorPanel, {
      workspace: wsOf(role),
      onDenied: noop,
      igApi: f.igApi,
      analysisApi: f.analysisApi,
      now: NOW,
      onOpenSettings: role === "manager" ? () => opened.push("settings") : undefined,
      ...extra,
    }),
  );
  await findByTestId(v.container, "ig-connection");
  await tick();
  return { ...v, f, opened };
}

describe("Instagram state on Creator x Marka (spec 0018, 0022)", () => {
  it("no control to connect or remove here, for any role; the connection is read without counts (R-11, M-4)", async () => {
    for (const role of ["manager", "editor", "viewer"] as const) {
      for (const start of [IG_NOT_LINKED, igConnection()]) {
        const { container, f, unmount } = await screen(role, start);
        for (const text of ["Instagram'ı bağla", "Meta hesabını bağla", "Bağlantıyı kaldır", "Kaldır"]) {
          assert.equal(button(container, text), undefined, `${role} ${text}`);
        }
        assert.equal(container.querySelector("[role='alertdialog']"), null);
        assert.ok(f.log.includes("ig.get") && !f.log.includes("ig.get.counts"));
        unmount();
      }
    }
  });

  it("not linked: the manager is sent to Settings; the others are told the manager connects (AC-9)", async () => {
    const m = await screen("manager", IG_NOT_LINKED);
    assert.match(m.container.textContent!, /Instagram hesabı bağlı değil/);
    assert.match(m.container.textContent!, /Ayarlar › Bağlı hesaplar.*bağlayın/);
    fireEvent.click(button(m.container, SETTINGS)!);
    assert.deepEqual(m.opened, ["settings"]);
    // no analysis area until an account is linked
    assert.equal(m.container.querySelector("[data-testid='creator-analysis']"), null);
    m.unmount();
    for (const role of ["editor", "viewer"] as const) {
      const { container, unmount } = await screen(role, IG_NOT_LINKED);
      assert.match(container.textContent!, /Instagram hesabı bağlı değil/);
      assert.match(container.textContent!, /Hesabı bu şirketin Yöneticisi bağlayabilir\./);
      assert.equal(button(container, SETTINGS), undefined);
      unmount();
    }
  });

  it("a page-only Meta connection is no Instagram here: no analysis (spec 0022 R-10)", async () => {
    const pageOnly = igConnection({ username: null, pageName: "Badem Kahvaltı Evi" });
    const { container, unmount } = await screen("editor", pageOnly);
    assert.match(container.textContent!, /Instagram hesabı bağlı değil/);
    assert.equal(container.querySelector("[data-testid='creator-analysis']"), null);
    assert.equal(button(container, "Analizi başlat"), undefined);
    unmount();
  });

  it("linked: username, linker, time and status for every role; where it is managed (AC-9)", async () => {
    for (const role of ["manager", "editor", "viewer"] as const) {
      const { container, unmount } = await screen(role);
      assert.match(container.textContent!, /@thedidivibe/);
      assert.match(container.textContent!, /Bağlayan: ayse@ornek\.com · 15 Ara 2026/);
      assert.equal(container.querySelector("[data-testid='ig-status']")!.textContent, "Durum: Bağlı");
      assert.match(container.textContent!, /Bağlantıyı bu şirketin Yöneticisi “Ayarlar › Bağlı hesaplar”da yönetir\./);
      assert.equal(container.querySelector("[data-testid='ig-expiry']"), null);
      assert.equal(Boolean(button(container, SETTINGS)), role === "manager");
      assert.deepEqual(await axeViolations(container), []);
      unmount();
    }
  });

  it("access ends in under 10 days: every role sees the warning; only the manager a way to Settings (G-3)", async () => {
    const soon = igConnection({ accessExpiresAt: "2026-12-24T11:20:00Z" });
    const { container, unmount } = await screen("manager", soon);
    const warning = container.querySelector("[data-testid='ig-expiry']")!;
    assert.match(warning.textContent!, /Instagram erişimi 24 Ara 2026'da sona eriyor\./);
    assert.match(warning.textContent!, /sona eriyor\. Yeniden bağlayarak uzatın\./);
    assert.doesNotMatch(warning.textContent!, /Analizi yenileyerek/); // Revision 2: the token is never renewed
    assert.ok(button(warning, SETTINGS));
    unmount();
    const viewer = await screen("viewer", soon);
    assert.ok(viewer.container.querySelector("[data-testid='ig-expiry']"));
    assert.equal(button(viewer.container.querySelector("[data-testid='ig-expiry']")!, SETTINGS), undefined);
    viewer.unmount();
    assert.deepEqual([2026, 2027, 2030, 2040, 2100].map(yearSuffix), ["da", "de", "da", "ta", "de"]);
  });

  it("broken: the message for every role; no analysis can start (AC-7)", async () => {
    const broken = igConnection({ status: "broken" });
    const { container, unmount } = await screen("manager", broken);
    const alert = container.querySelector("[data-testid='ig-alert']")!;
    assert.match(alert.textContent!, /Instagram bağlantısı koptu\. Ayarlar › Bağlı hesaplar'dan yeniden bağlayın\./);
    assert.ok(button(alert, SETTINGS));
    assert.equal(container.querySelector("[data-testid='ig-status']")!.textContent, "Durum: Bağlantı koptu");
    unmount();
    const editor = await screen("editor", broken);
    assert.match(editor.container.querySelector("[data-testid='ig-alert']")!.textContent!, /Yöneticisi yeniden bağlayabilir/);
    assert.equal(button(editor.container, "Analizi başlat"), undefined);
    editor.unmount();
  });
});
