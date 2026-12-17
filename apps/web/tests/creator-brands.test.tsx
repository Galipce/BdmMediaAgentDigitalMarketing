import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type { CreatorBrandRow } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";
import { fakeCreator, igConnection } from "./creator-fixtures.ts";

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { CreatorBrands, proposalState } = await import("../src/components/creator/creator-brands.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);

const ROWS: CreatorBrandRow[] = [
  { id: "b1", name: "Lumen Kozmetik", proposalAt: "2026-12-16T11:05:00Z", basedOnPreviousAnalysis: false },
  { id: "b2", name: "Kahve Durağı", proposalAt: null, basedOnPreviousAnalysis: false },
  { id: "b3", name: "Patika Outdoor", proposalAt: "2026-12-10T08:00:00Z", basedOnPreviousAnalysis: true },
];

async function list(rows: CreatorBrandRow[], overrides: Record<string, unknown> = {}) {
  const f = fakeCreator(igConnection(), undefined, { analysis: overrides }, rows);
  const opened: string[] = [];
  let added = 0;
  let denied = 0;
  const v = render(
    React.createElement(CreatorBrands, {
      workspaceId: "a",
      api: f.analysisApi,
      onDenied: () => denied++,
      onOpenBrand: (id: string) => opened.push(id),
      onAddBrand: () => added++,
    }),
  );
  const root = await findByTestId(v.container, "creator-brands");
  await tick();
  return { ...v, root, opened, added: () => added, denied: () => denied };
}

describe("Creator x Marka — brands and proposals (spec 0019 AC-11)", () => {
  it("each brand with its proposal state, opening the brand's page by keyboard or click", async () => {
    const { root, opened, unmount } = await list(ROWS);
    assert.equal(root.querySelector("h2")?.textContent, "Markalar ve öneriler");
    assert.match(root.textContent!, /Bir markaya özel öneri, markanın sayfasında hazırlanır\./);
    const items = [...root.querySelectorAll("li")].map((li) => li.textContent);
    assert.equal(items.length, 3);
    assert.match(items[0]!, /^Lumen KozmetikÖneri var · 16 Ara \d{2}:\d{2}$/);
    assert.equal(items[1], "Kahve DurağıÖneri yok");
    assert.equal(items[2], "Patika OutdoorÖneri var · önceki analize dayanıyor");
    const lumen = button(root, "Lumen Kozmetik")!;
    assert.equal(lumen.tagName, "BUTTON"); // reachable and usable by keyboard
    fireEvent.click(lumen);
    assert.deepEqual(opened, ["b1"]);
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("no brand yet: the empty state and a way to add one", async () => {
    const { root, added, unmount } = await list([]);
    assert.match(root.textContent!, /Henüz marka yok\. Öneri hazırlamak için önce bir marka ekleyin\./);
    fireEvent.click(button(root, "Markalar sekmesinde marka ekle")!);
    assert.equal(added(), 1);
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("a failed load offers a retry; a role taken away re-reads the member", async () => {
    let calls = 0;
    const brands = async () => (++calls === 1 ? failure(503, "UNAVAILABLE", "Sunucu yanıt vermiyor.") : { ok: true, data: { brands: ROWS } });
    const { root, unmount } = await list(ROWS, { brands });
    assert.match(root.textContent!, /Markalar yüklenemedi\./);
    fireEvent.click(button(root, "Tekrar dene")!);
    await tick();
    assert.equal(root.querySelectorAll("li").length, 3);
    unmount();
    const gone = await list(ROWS, { brands: async () => failure(404, "WORKSPACE_NOT_FOUND", "Şirket bulunamadı.") });
    assert.equal(gone.denied(), 1);
    gone.unmount();
  });

  it("the state texts are the design's", () => {
    assert.equal(proposalState(ROWS[1]).text, "Öneri yok");
    assert.equal(proposalState(ROWS[2]).text, "Öneri var · önceki analize dayanıyor");
  });
});
