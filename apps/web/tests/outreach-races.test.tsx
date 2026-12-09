import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { brand, failure, fakeApi, wsOf } from "./brands-fixtures.ts";
import { fakeOutreach, makeDraft } from "./outreach-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, findAllByTestId, findByText, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { OutreachPanel } = await import("../src/components/outreach/outreach-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const byText = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

function panel(drafts = [makeDraft("d1")], overrides: Record<string, unknown> = {}) {
  const out = fakeOutreach(drafts, {}, overrides);
  const view = render(React.createElement(OutreachPanel, { workspace: wsOf("editor"), brand: brand("b1", "Lavanta Kozmetik", "candidate"), onBack: noop, onBrandChanged: noop, onDenied: noop, api: out.api, brands: fakeApi([]).api }));
  return { ...view, out };
}

describe("Outreach races (spec 0013 review round 1)", () => {
  it("save after someone approved: the reason stays on screen and the approved text shows (L-1)", async () => {
    const { container, out, unmount } = panel();
    await findAllByTestId(container, "draft-row");
    fireEvent.click(container.querySelector("[data-testid='draft-row']")!);
    await findByTestId(container, "draft-view");
    await tick();
    // a manager approves meanwhile; this editor's save is refused
    out.drafts.set("d1", makeDraft("d1", { status: "approved", approvedBy: "ayse@ornek.com", approvedAt: "2026-12-09T08:42:00Z" }));
    (out.api as unknown as Record<string, unknown>).edit = async () => failure(409, "DRAFT_APPROVED", "Onaylanan taslak değiştirilemez ve silinemez.");
    fireEvent.change(container.querySelector("#dd-body")!, { target: { value: "Benim düzenlemem" } });
    fireEvent.click(byText(container, "Kaydet")!);
    await findByText(container, "Taslak kaydedilmedi: bu taslak bu arada onaylandı.");
    await tick();
    assert.equal(container.querySelector("[data-testid='draft-alert']")?.textContent, "Taslak kaydedilmedi: bu taslak bu arada onaylandı.");
    assert.equal(container.querySelector("#dd-body"), null, "approved: read-only now");
    assert.ok(container.querySelector("[data-testid='draft-body']")?.textContent?.startsWith("Merhaba"));
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("generate with the connection lost: no 'slot kept' promise, the list is checked again (L-5)", async () => {
    let lists = 0;
    const { container, out, unmount } = panel([], {
      generate: async () => ({ ok: false, status: 0, offline: true, code: "OFFLINE", message: "Sunucuya ulaşılamıyor.", details: [] }),
    });
    const realList = (out.api as unknown as { list: () => Promise<unknown> }).list;
    (out.api as unknown as { list: () => Promise<unknown> }).list = async () => { lists++; return realList(); };
    fireEvent.click(await findByText(container, "İlk taslağı oluştur"));
    const form = await findByTestId(container, "draft-form");
    const before = lists;
    fireEvent.submit(form);
    await findByText(container, "Sonuç alınamadı.");
    await tick();
    const alert = container.querySelector("[data-testid='draft-form-alert']")!.textContent ?? "";
    assert.ok(alert.includes("taslak oluşmuş olabilir"));
    assert.ok(!alert.includes("düşülmedi"), alert);
    assert.ok(lists > before, "the list is loaded again");
    unmount();
  });
});
