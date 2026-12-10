import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { brand, fakeApi, summary, wsOf } from "./brands-fixtures.ts";
import { NOT_LINKED, connection, fakeGmail } from "./gmail-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { GmailConnectionView } = await import("../src/components/gmail/gmail-connection.tsx");
const { BrandsPanel } = await import("../src/components/brands/brands-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

async function screen(role: "manager" | "editor" | "viewer", start = connection(), extra: Record<string, unknown> = {}, overrides: Record<string, unknown> = {}) {
  const g = fakeGmail(start, overrides);
  const went: string[] = [];
  const v = render(React.createElement(GmailConnectionView, { workspace: wsOf(role), onBack: noop, onDenied: noop, api: g.api, navigate: (u: string) => went.push(u), ...extra }));
  await findByTestId(v.container, "gmail-status");
  await tick();
  return { ...v, g, went };
}

describe("Gmail connection screen (spec 0014)", () => {
  it("linked shows address, linker, time; a manager can replace or remove (AC-1)", async () => {
    const { container, unmount } = await screen("manager");
    const facts = container.querySelector("[data-testid='gmail-facts']")!.textContent!;
    assert.match(facts, /thedidivibe@gmail\.com/);
    assert.match(facts, /thedidivibe \(şirket adı\)/);
    assert.match(facts, /Yalnızca e-posta gönderme/);
    assert.match(facts, /sahip@ornek\.com · 10 Ara 2026/);
    assert.equal(container.querySelector("[data-testid='gmail-status']")!.textContent, "Durum: Bağlı");
    assert.ok(byText(container, "Başka hesap bağla"));
    assert.ok(byText(container, "Bağlantıyı kaldır"));
    assert.equal(byText(container, "Gmail'i bağla"), undefined);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("not linked: the permission note, then the move to Google's consent page", async () => {
    const { container, g, went, unmount } = await screen("manager", NOT_LINKED);
    assert.match(container.textContent!, /yalnızca "bu hesap adına e-posta gönder"dir/);
    assert.match(container.textContent!, /Gmail parolanızı istemez/);
    fireEvent.click(byText(container, "Gmail'i bağla")!);
    await tick();
    assert.deepEqual(g.log, ["get", "connect"]);
    assert.deepEqual(went, ["https://accounts.google.com/o/oauth2/v2/auth?state=s1"]);
    assert.match(container.querySelector("[data-testid='gmail-live']")!.textContent!, /Google izin ekranına yönlendiriliyorsunuz/);
    assert.ok(byText(container, "Yönlendiriliyor…"));
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("came back denied or failed: Bağlantı kurulmadı (AC-1)", async () => {
    for (const returned of ["denied", "failed"]) {
      const { container, unmount } = await screen("manager", NOT_LINKED, { returned });
      const alert = container.querySelector("[data-testid='gmail-alert']")!;
      assert.match(alert.textContent!, /Bağlantı kurulmadı\./);
      assert.match(alert.textContent!, /Panelde hiçbir şey saklanmadı/);
      unmount();
    }
    const { container, unmount } = await screen("manager", connection(), { returned: "connected" });
    assert.match(container.querySelector("[data-testid='gmail-live']")!.textContent!, /Gmail bağlandı\./);
    unmount();
  });

  it("broken: the fixed message and Yeniden bağla (AC-3)", async () => {
    const { container, unmount } = await screen("manager", connection({ status: "broken" }));
    assert.match(container.querySelector("[data-testid='gmail-alert']")!.textContent!, /Gmail bağlantısı koptu; Yönetici yeniden bağlamalı\./);
    assert.equal(container.querySelector("[data-testid='gmail-status']")!.textContent, "Durum: Bağlantı koptu");
    assert.ok(byText(container, "Yeniden bağla"));
    assert.ok(byText(container, "Bağlantıyı kaldır"));
    unmount();
  });

  it("remove: a dialog that keeps the focus, Esc closes it; removal says so; Google failure noted (AC-2)", async () => {
    const { container, g, unmount } = await screen("manager");
    const open = byText(container, "Bağlantıyı kaldır")!;
    fireEvent.click(open);
    const dialog = container.querySelector("[role='alertdialog']")!;
    assert.ok(dialog);
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    assert.equal(document.activeElement?.textContent, "Bağlantıyı kaldır");
    fireEvent.keyDown(document, { key: "Escape" });
    await tick();
    assert.equal(container.querySelector("[role='alertdialog']"), null);
    assert.equal(document.activeElement, open);
    fireEvent.click(open);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Bağlantıyı kaldır")!);
    await tick();
    assert.ok(g.log.includes("remove"));
    assert.match(container.querySelector("[data-testid='gmail-live']")!.textContent!, /Bağlantı kaldırıldı\. Panelde saklanan erişim bilgisi silindi/);
    assert.equal(container.querySelector("[data-testid='gmail-status']")!.textContent, "Durum: Bağlı değil");
    unmount();

    const failed = await screen("manager", connection(), {}, {
      remove: async () => ({ ok: true, data: { connection: NOT_LINKED, revokeFailed: true } }),
    });
    fireEvent.click(byText(failed.container, "Bağlantıyı kaldır")!);
    fireEvent.click(byText(failed.container.querySelector("[role='alertdialog']")!, "Bağlantıyı kaldır")!);
    await tick();
    assert.match(failed.container.querySelector("[data-testid='gmail-alert']")!.textContent!, /Google'daki izin geri alınamadı\./);
    failed.unmount();
  });

  it("editor and viewer see the state only; a linker who left is noted (AC-9, G-6)", async () => {
    for (const role of ["editor", "viewer"] as const) {
      const { container, unmount } = await screen(role, connection({ linkedBy: "ayse@ornek.com", linkedByActive: false }));
      assert.match(container.textContent!, /ayse@ornek\.com/);
      assert.match(container.textContent!, /artık bu şirkette değil; bağlantı şirkete ait olduğu için duruyor/);
      assert.match(container.textContent!, /Bağlantıyı bu şirketin Yöneticisi yönetir/);
      for (const label of ["Gmail'i bağla", "Başka hesap bağla", "Bağlantıyı kaldır", "Yeniden bağla"]) {
        assert.equal(byText(container, label), undefined, `${role}: ${label}`);
      }
      unmount();
    }
    const { container, unmount } = await screen("viewer", NOT_LINKED);
    assert.match(container.textContent!, /Gmail'i bu şirketin Yöneticisi bağlar/);
    assert.equal(container.querySelectorAll("button").length, 1); // only "‹ Markalar"
    unmount();
  });

  it("the Markalar header shows the state to every role and opens the screen; Google's return opens it directly", async () => {
    const b = brand("b1", "Lavanta Kozmetik", "candidate");
    const brands = fakeApi([b]);
    void summary;
    const g = fakeGmail(connection());
    const v = render(React.createElement(BrandsPanel, { workspace: wsOf("viewer"), api: brands.api, gmail: g.api }));
    const entry = await findByTestId(v.container, "gmail-entry");
    await tick();
    assert.match(entry.textContent!, /Gmail bağlantısı/);
    assert.match(entry.textContent!, /Bağlı/);
    fireEvent.click(entry);
    await findByTestId(v.container, "gmail-connection");
    fireEvent.click(byText(v.container, "‹ Markalar")!);
    await findByTestId(v.container, "brands-panel");
    v.unmount();

    const back = render(React.createElement(BrandsPanel, { workspace: wsOf("manager"), api: brands.api, gmail: fakeGmail(NOT_LINKED).api, gmailReturn: "denied" }));
    await findByTestId(back.container, "gmail-connection");
    await findByText(back.container, "Bağlantı kurulmadı.");
    back.unmount();
  });
});

describe("Gmail connection — review round 1 fixes (spec 0014)", () => {
  it("I-6: only Google's consent page is opened", async () => {
    const { container, went, unmount } = await screen("manager", NOT_LINKED, {}, {
      connect: async () => ({ ok: true, data: { authorizationUrl: "https://kotu.example/oauth" } }),
    });
    fireEvent.click(byText(container, "Gmail'i bağla")!);
    await tick();
    assert.deepEqual(went, []);
    assert.match(container.querySelector("[data-testid='gmail-alert']")!.textContent!, /Google izin ekranı açılamadı/);
    assert.ok(byText(container, "Gmail'i bağla"));
    unmount();
  });

  it("L-5: after the removal the focus is on the card's title", async () => {
    const { container, unmount } = await screen("manager");
    fireEvent.click(byText(container, "Bağlantıyı kaldır")!);
    fireEvent.click(byText(container.querySelector("[role='alertdialog']")!, "Bağlantıyı kaldır")!);
    await tick();
    await tick();
    assert.equal(document.activeElement?.id, "gm-title");
    unmount();
  });
});
