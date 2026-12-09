import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { brand, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach, makeDraft } from "./outreach-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findAllByText, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { BrandsPanel } = await import("../src/components/brands/brands-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

async function openOutreach(role: "manager" | "editor" | "viewer", drafts = [makeDraft("d1"), makeDraft("d2", { status: "approved", approvedBy: "sahip@ornek.com", approvedAt: "2026-12-09T08:42:00Z" })], opts = {}) {
  const brands = fakeApi([brand("b1", "Lavanta Kozmetik", "candidate")]);
  const out = fakeOutreach(drafts, opts);
  const view = render(React.createElement(BrandsPanel, { workspace: wsOf(role), api: brands.api, outreach: out.api }));
  await findAllByText(view.container, "Lavanta Kozmetik");
  fireEvent.click(view.container.querySelector("[data-testid='brand-row'] th button")!);
  const detail = await findByTestId(view.container, "brand-detail");
  await tick();
  fireEvent.click(byText(detail, "İletişim taslakları")!);
  const panel = await findByTestId(view.container, "outreach-panel");
  await tick();
  return { ...view, panel, out, brands };
}

describe("Outreach panel (spec 0013)", () => {
  it("link only for a creator brand (AC-1): the brand page opens the drafts and goes back", async () => {
    const { container, panel, out, unmount } = await openOutreach("editor");
    assert.equal(panel.querySelector("h1")?.textContent, "İletişim taslakları");
    assert.equal(container.querySelectorAll("[data-testid='draft-row']").length, 2);
    assert.equal(container.querySelector("[data-testid='outreach-quota']")?.textContent, "Bugün kalan taslak hakkı: 27 / 30");
    assert.ok(container.textContent?.includes("Bir taslak seçin"));
    assert.deepEqual(await axeViolations(container), []);
    assert.ok(out.log.includes("list"));
    fireEvent.click(byText(panel, "‹ Lavanta Kozmetik")!);
    await findByTestId(container, "brand-detail");
    unmount();
  });

  it("empty: the first draft button for writers; loading; offline with retry", async () => {
    const { container, unmount } = await openOutreach("editor", []);
    const empty = container.querySelector("[data-testid='outreach-empty']")!;
    assert.ok(byText(empty, "İlk taslağı oluştur"));
    fireEvent.click(byText(empty, "İlk taslağı oluştur")!);
    await findByTestId(container, "draft-form");
    unmount();

    let down = true;
    const brands = fakeApi([brand("b1", "Lavanta Kozmetik", "candidate")]);
    const out = fakeOutreach([makeDraft("d1")]);
    const realList = (out.api as unknown as { list: () => Promise<unknown> }).list;
    (out.api as unknown as { list: () => Promise<unknown> }).list = async () =>
      down ? { ok: false, status: 0, offline: true, code: "OFFLINE", message: "Sunucuya ulaşılamıyor.", details: [] } : realList();
    const v = render(React.createElement(BrandsPanel, { workspace: wsOf("editor"), api: brands.api, outreach: out.api }));
    await findAllByText(v.container, "Lavanta Kozmetik");
    fireEvent.click(v.container.querySelector("[data-testid='brand-row'] th button")!);
    await findByTestId(v.container, "brand-detail");
    await tick();
    fireEvent.click(byText(v.container, "İletişim taslakları")!);
    await findByText(v.container, "Taslaklar yüklenemedi.");
    down = false;
    fireEvent.click(byText(v.container, "Tekrar dene")!);
    await findByTestId(v.container, "draft-row");
    v.unmount();
  });

  it("viewer sees no controls (AC-11)", async () => {
    const { container, unmount } = await openOutreach("viewer");
    assert.equal(byText(container, "Taslak oluştur"), undefined);
    assert.equal(container.querySelector("[data-testid='outreach-quota']"), null);
    for (const row of [0, 1]) {
      fireEvent.click(container.querySelectorAll("[data-testid='draft-row']")[row]);
      const view = await findByTestId(container, "draft-view");
      await tick();
      for (const control of ["Kaydet", "Onayla", "Taslağı sil", "Konuyu kopyala", "Metni kopyala", "Taslak olarak çoğalt"]) {
        assert.equal(byText(view, control), undefined, control);
      }
      assert.equal(view.querySelector("textarea"), null);
      assert.ok(view.querySelector("[data-testid='draft-body']")?.textContent?.includes("Merhaba"));
    }
    assert.deepEqual(await axeViolations(container), []);
    const viewerEmpty = await openOutreach("viewer", []);
    const empty = viewerEmpty.container.querySelector("[data-testid='outreach-empty']")!;
    assert.equal(empty.querySelector("button"), null);
    assert.ok(empty.textContent?.includes("Taslakları bu şirketteki Editör ve Yöneticiler hazırlar."));
    viewerEmpty.unmount();
    unmount();
  });

  it("an editor sees no approve; a manager approves the shown version", async () => {
    const ed = await openOutreach("editor");
    fireEvent.click(ed.container.querySelectorAll("[data-testid='draft-row']")[1]);
    const view = await findByTestId(ed.container, "draft-view");
    await tick();
    assert.ok(byText(view, "Kaydet") && !byText(view, "Onayla"));
    ed.unmount();

    const mg = await openOutreach("manager");
    fireEvent.click(mg.container.querySelectorAll("[data-testid='draft-row']")[1]);
    const mview = await findByTestId(mg.container, "draft-view");
    await tick();
    fireEvent.click(byText(mview, "Onayla")!);
    await findByText(mg.container, "Metni kopyala");
    assert.ok(mg.out.log.includes("approve d1 v1"));
    mg.unmount();
  });

  it("approval sends the version on screen, not a fixed one (VERIFY round 1 F-2)", async () => {
    const drafts = [
      makeDraft("d1", { version: 3 }),
      makeDraft("d2", { status: "approved", approvedBy: "sahip@ornek.com", approvedAt: "2026-12-09T08:42:00Z" }),
    ];
    const mg = await openOutreach("manager", drafts);
    fireEvent.click(mg.container.querySelectorAll("[data-testid='draft-row']")[1]);
    const mview = await findByTestId(mg.container, "draft-view");
    await tick();
    fireEvent.click(byText(mview, "Onayla")!);
    await findByText(mg.container, "Metni kopyala");
    assert.deepEqual(mg.out.log.filter((l) => l.startsWith("approve")), ["approve d1 v3"]);
    mg.unmount();
  });

  it("delete: the dialog, then the draft is gone; a draft deleted meanwhile reads as not found", async () => {
    const { container, out, unmount } = await openOutreach("editor");
    fireEvent.click(container.querySelectorAll("[data-testid='draft-row']")[1]);
    const view = await findByTestId(container, "draft-view");
    await tick();
    fireEvent.click(byText(view, "Taslağı sil")!);
    const dialog = container.querySelector("[role='alertdialog']")!;
    await tick();
    assert.equal(document.activeElement?.textContent, "Vazgeç");
    fireEvent.click(byText(dialog, "Taslağı sil")!);
    await tick();
    assert.ok(out.log.includes("remove d1"));
    assert.equal(container.querySelectorAll("[data-testid='draft-row']").length, 1);
    out.drafts.delete("d2");
    fireEvent.click(container.querySelector("[data-testid='draft-row']")!);
    await findByTestId(container, "draft-gone");
    unmount();
  });
});
