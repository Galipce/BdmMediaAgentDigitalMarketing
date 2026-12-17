import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { failure, OFFLINE } from "./brands-fixtures.ts";
import { fakeProposal, proposalOf, proposalState } from "./creator-fixtures.ts";
import { PROPOSAL_REASON_MESSAGES } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { ProposalCard } = await import("../src/components/creator/proposal-card.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const text = (root: Element) => root.textContent ?? "";

async function card(writer: boolean, start = proposalState(), overrides: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) {
  const f = fakeProposal(start, overrides);
  let denied = 0;
  const opened: string[] = [];
  const v = render(
    React.createElement(ProposalCard, {
      workspaceId: "a",
      brandId: "b1",
      writer,
      api: f.api,
      onDenied: () => denied++,
      onOpenCreator: () => opened.push("creator"),
      ...extra,
    }),
  );
  const root = await findByTestId(v.container, "proposal-card");
  await tick();
  return { ...v, root, f, opened, denied: () => denied };
}

describe("Collaboration proposal card (spec 0019)", () => {
  it("1 · no analysis: the info, a way to the analysis, no button (AC-3)", async () => {
    const { root, opened, unmount } = await card(true, proposalState({ analysisGeneratedAt: null }));
    assert.match(text(root), /Önce creator analizini başlatın\. Öneri, creator analizindeki sayılara dayanır\./);
    assert.equal(button(root, "Öneri hazırla"), undefined);
    fireEvent.click(button(root, "Creator x Marka sekmesine git")!);
    assert.deepEqual(opened, ["creator"]);
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("2, 3 · no proposal yet: an editor prepares, a viewer reads why there is none (AC-10)", async () => {
    const editor = await card(true);
    assert.match(text(editor.root), /Creator analizine ve markanın bilgilerine dayanan, bu markaya özel bir öneri hazırlayın\./);
    assert.ok(button(editor.root, "Öneri hazırla"));
    assert.match(text(editor.root), /Bugün kalan: 10 \/ 10/);
    assert.deepEqual(await axeViolations(editor.root), []);
    editor.unmount();
    const viewer = await card(false);
    assert.match(text(viewer.root), /Bu marka için henüz öneri yok\. Editör ya da Yönetici hazırlayabilir\./);
    assert.equal(viewer.root.querySelectorAll("button").length, 0);
    assert.doesNotMatch(text(viewer.root), /Bugün kalan/);
    viewer.unmount();
  });

  it("4 · preparing is announced, the button refuses a second send, then the four sections (AC-2, AC-11)", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((r) => (release = r));
    let calls = 0;
    const f = fakeProposal(proposalState());
    const prepare = async (ws: string, brand: string) => {
      calls++;
      await gate;
      return f.api.prepare(ws, brand);
    };
    const { root, unmount } = await card(true, proposalState(), { prepare });
    fireEvent.click(button(root, "Öneri hazırla")!);
    await tick();
    const status = root.querySelector("[role='status']")!;
    assert.equal(status.textContent, "Öneri hazırlanıyor. Bu bir dakikaya kadar sürebilir.");
    const busy = button(root, "Hazırlanıyor…")!;
    assert.equal(busy.getAttribute("aria-disabled"), "true");
    fireEvent.click(busy);
    assert.equal(calls, 1);
    release();
    await tick();
    assert.equal(status.textContent, "Öneri hazırlandı.");
    for (const h of ["Uyum özeti", "İçerik fikirleri", "Format ve sıklık", "Takip edilecek ölçütler"]) {
      assert.ok([...root.querySelectorAll("h3")].some((e) => e.textContent === h), h);
    }
    assert.equal(root.querySelectorAll("ol li").length, 3);
    assert.equal(root.querySelector("ol li strong")?.textContent, "3 adımlık sabah rutini");
    assert.equal(root.querySelectorAll("ul li").length, 3);
    assert.match(text(root), /4 haftada 3 Reels\/video \+ 1 carousel/);
    assert.match(root.querySelector("[data-testid='proposal-meta']")!.textContent!, /^ayse@ornek\.com hazırladı · .+ · .+ tarihli creator analizine dayanır$/);
    assert.match(text(root), /Bugün kalan öneri hakkı: 9 \/ 10/);
    assert.ok(button(root, "Öneriyi yenile"));
    // exactly the four sections: no price, budget or fee section (R-5)
    assert.deepEqual([...root.querySelectorAll("h3")].map((e) => e.textContent), ["Uyum özeti", "İçerik fikirleri", "Format ve sıklık", "Takip edilecek ölçütler"]);
    assert.deepEqual(await axeViolations(root), []);
    unmount();
  });

  it("every role reads a ready proposal; a viewer has no control (AC-2, AC-10)", async () => {
    const { root, unmount } = await card(false, proposalState({ proposal: proposalOf(), remainingToday: 7 }));
    assert.match(text(root), /Kitlenin %46'sı/);
    assert.equal(root.querySelectorAll("button").length, 0);
    assert.doesNotMatch(text(root), /Bugün kalan/);
    unmount();
  });

  it("5 · an analysis older than 30 days warns but does not block (AC-3)", async () => {
    const { root, unmount } = await card(true, proposalState({ analysisOld: true }));
    assert.equal(root.querySelector("[data-testid='proposal-old']")?.textContent, "Analiz 30 günden eski; önce yenilemeyi düşünün.");
    assert.ok(button(root, "Öneri hazırla"));
    unmount();
  });

  it("6 · a proposal on the previous analysis says so (AC-4)", async () => {
    const { root, unmount } = await card(true, proposalState({ proposal: proposalOf({ basedOnPreviousAnalysis: true }) }));
    assert.match(text(root), /Öneri önceki analize dayanıyor\. Güncel analizle yeniden hazırlayabilirsiniz\./);
    assert.ok(button(root, "Öneriyi yenile"));
    unmount();
  });

  it("7 · the day's 10 used: the note, no button, 0 left (AC-5)", async () => {
    const { root, unmount } = await card(true, proposalState({ remainingToday: 0 }));
    const alert = [...root.querySelectorAll("[role='alert']")].map((e) => e.textContent).join(" ");
    assert.match(alert, /Bugünkü 10 öneri hakkı doldu\. Yarın \(Türkiye saatiyle 00:00'dan sonra\) yeniden hazırlayabilirsiniz\./);
    assert.equal(button(root, "Öneri hazırla"), undefined);
    assert.match(text(root), /Bugün kalan: 0 \/ 10/);
    unmount();
  });

  it("8 · another member is preparing: said, no button (AC-6)", async () => {
    const { root, unmount } = await card(true, proposalState({ running: true }));
    assert.match(text(root), /Bu marka için öneri hazırlanıyor\. Bitince sayfayı yenileyin\./);
    assert.equal(button(root, "Öneri hazırla"), undefined);
    unmount();
  });

  it("9 · a model failure keeps the previous proposal, says no slot was used, offers a retry (AC-5)", async () => {
    for (const code of ["AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT"]) {
      const prepare = async () => failure(502, code, PROPOSAL_REASON_MESSAGES[code as "AI_TIMEOUT"]);
      const { root, unmount } = await card(true, proposalState({ proposal: proposalOf(), remainingToday: 7 }), { prepare });
      fireEvent.click(button(root, "Öneriyi yenile")!);
      await tick();
      const alert = [...root.querySelectorAll("[role='alert']")].map((e) => e.textContent).join(" ");
      assert.match(alert, /Öneri hazırlanamadı\. Günlük hakkınızdan düşülmedi\. Birazdan tekrar deneyin\./, code);
      assert.ok(button(root, "Tekrar dene"), code);
      assert.match(text(root), /Kitlenin %46'sı/, code); // the previous proposal stays
      assert.match(text(root), /Bugün kalan öneri hakkı: 7 \/ 10/, code);
      unmount();
    }
  });

  it("a refusal for running, limit or no analysis re-reads what the server holds", async () => {
    let state = proposalState();
    const get = async () => ({ ok: true, data: state });
    const prepare = async () => {
      state = proposalState({ running: true });
      return failure(409, "PROPOSAL_RUNNING", PROPOSAL_REASON_MESSAGES.PROPOSAL_RUNNING);
    };
    const { root, unmount } = await card(true, state, { get, prepare });
    fireEvent.click(button(root, "Öneri hazırla")!);
    await tick();
    assert.match(text(root), /Bu marka için öneri hazırlanıyor\./);
    assert.equal(button(root, "Öneri hazırla"), undefined);
    unmount();
  });

  it("the answer lost on the way: a proposal made after all is shown, else the failure", async () => {
    let state = proposalState();
    const get = async () => ({ ok: true, data: state });
    const madeAnyway = async () => {
      state = proposalState({ proposal: proposalOf(), remainingToday: 9 });
      return OFFLINE;
    };
    const a = await card(true, state, { get, prepare: madeAnyway });
    fireEvent.click(button(a.root, "Öneri hazırla")!);
    await tick();
    await tick();
    assert.match(text(a.root), /Kitlenin %46'sı/);
    assert.equal(a.root.querySelector("[role='status']")?.textContent, "Öneri hazırlandı.");
    a.unmount();
    state = proposalState();
    const b = await card(true, state, { get, prepare: async () => OFFLINE });
    fireEvent.click(button(b.root, "Öneri hazırla")!);
    await tick();
    await tick();
    assert.match(text(b.root), /Sunucuya ulaşılamıyor/);
    b.unmount();
  });

  it("a role taken away meanwhile asks the page to re-read the member", async () => {
    const prepare = async () => failure(404, "WORKSPACE_NOT_FOUND", "Şirket bulunamadı.");
    const { root, denied, unmount } = await card(true, proposalState(), { prepare });
    fireEvent.click(button(root, "Öneri hazırla")!);
    await tick();
    assert.equal(denied(), 1);
    unmount();
  });

  it("tells the page the brand's proposal time (for the drafts' option)", async () => {
    const seen: (string | null)[] = [];
    const { root, unmount } = await card(true, proposalState(), {}, { onProposal: (at: string | null) => seen.push(at) });
    fireEvent.click(button(root, "Öneri hazırla")!);
    await tick();
    assert.deepEqual(seen, [null, "2026-12-16T11:05:00Z"]);
    unmount();
  });
});
