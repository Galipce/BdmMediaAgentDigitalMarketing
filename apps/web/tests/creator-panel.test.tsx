import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { wsOf } from "./brands-fixtures.ts";
import { EMPTY_ANALYSIS, analysisOf, fakeCreator, igConnection } from "./creator-fixtures.ts";
import type { CreatorAnalysisResponse } from "@bdm/shared";

const React = await import("react");
const { render, fireEvent, act, findByTestId, configure } = await import("@testing-library/react");
configure({ asyncUtilTimeout: 5000 });
const { CreatorPanel } = await import("../src/components/creator/creator-panel.tsx");

const tick = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const noop = () => {};
const button = (root: Element, text: string) => [...root.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const NOW = () => new Date("2026-12-15T12:00:00Z");
const READY: CreatorAnalysisResponse = { analysis: analysisOf(), remainingToday: 2, running: false };

async function screen(role: "manager" | "editor" | "viewer", analysis: CreatorAnalysisResponse = EMPTY_ANALYSIS, overrides: Record<string, unknown> = {}, connection = igConnection()) {
  const f = fakeCreator(connection, analysis, overrides);
  let denied = 0;
  const v = render(
    React.createElement(CreatorPanel, { workspace: wsOf(role), onDenied: () => denied++, igApi: f.igApi, analysisApi: f.analysisApi, discoveryApi: f.discoveryApi, navigate: noop, now: NOW }),
  );
  await findByTestId(v.container, "creator-analysis");
  await tick();
  return { ...v, f, denied: () => denied };
}

describe("Creator analysis screen (spec 0018)", () => {
  it("no analysis yet: an editor starts it; a viewer only reads (AC-4, AC-9)", async () => {
    const { container, unmount } = await screen("editor");
    assert.match(container.textContent!, /Henüz creator analizi yok/);
    assert.match(container.textContent!, /Ham veriler panelde saklanmaz\./);
    assert.match(container.textContent!, /Bugün kalan: 3 \/ 3 analiz/);
    assert.ok(button(container, "Analizi başlat"));
    assert.deepEqual(await axeViolations(container), []);
    unmount();
    const viewer = await screen("viewer");
    assert.match(viewer.container.textContent!, /Analizi bu şirketin Editörleri ve Yöneticileri başlatır\./);
    assert.equal(button(viewer.container, "Analizi başlat"), undefined);
    viewer.unmount();
  });

  it("starting: the preparing state is announced, then the analysis replaces it (AC-4, AC-10)", async () => {
    let release: () => void = noop;
    const held = new Promise<void>((r) => (release = r));
    const { container, f, unmount } = await screen("editor", EMPTY_ANALYSIS, {
      analysis: {
        start: async () => {
          f.log.push("an.start");
          await held;
          return { ok: true, data: READY };
        },
      },
    });
    const live = container.querySelector("[data-testid='analysis-live']")!;
    assert.equal(live.getAttribute("role"), "status");
    fireEvent.click(button(container, "Analizi başlat")!);
    await tick();
    assert.match(live.textContent!, /Analiz hazırlanıyor\..*en fazla 90 saniye sürer\./);
    // a second click does nothing while it runs
    fireEvent.click(button(container, "Analizi başlat") ?? container);
    await act(async () => {
      release();
      await held;
    });
    await tick();
    assert.equal(f.log.filter((c) => c === "an.start").length, 1);
    assert.equal(live.textContent, "");
    assert.match(container.textContent!, /Creator analizi/);
    unmount();
  });

  it("the analysis: who, when, period, the panel's numbers, sections and top posts (AC-4)", async () => {
    const { container, unmount } = await screen("manager", READY);
    const text = container.textContent!;
    assert.match(text, /ayse@ornek\.com · 15 Ara 2026/);
    assert.match(text, /Son 50 gönderi \(12 Eyl – 14 Ara 2026\) · istatistikler son 30 gün/);
    assert.match(text, /Bugün kalan: 2 \/ 3/);
    assert.ok(button(container, "Analizi yenile"));
    const tiles = [...container.querySelectorAll("[aria-label='Özet sayılar'] li")].map((l) => l.textContent!.replace(/ /g, " "));
    assert.deepEqual(tiles, ["Takipçi18,4 B", "Analiz edilen gönderi50", "30 günlük erişim212 B", "Ort. etkileşim / gönderi1.240"]);
    for (const heading of ["Niş ve ana konular", "Ton ve dil", "Güçlü formatlar", "Kitle özeti", "En iyi 2 gönderi", "İş birliğine uygun marka kategorileri"]) {
      assert.ok([...container.querySelectorAll("h3")].some((h) => h.textContent === heading), heading);
    }
    const rows = [...container.querySelectorAll("tbody tr")].map((r) => r.textContent);
    assert.deepEqual(rows, ["Reels221.870", "Karusel161.010", "Görsel12520"]);
    const links = [...container.querySelectorAll("ol a")] as HTMLAnchorElement[];
    assert.equal(links[0].href, "https://www.instagram.com/reel/A1/");
    assert.equal(links[0].rel, "noopener noreferrer");
    assert.match(text, /1 · Reels · 3 Kas 2026 · 4\.210 etkileşim/);
    assert.match(text, /Yaş25-34 %46/);
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });

  it("notes: no audience, few posts, captions not read (AC-5, G-6, R-7a)", async () => {
    const plain = await screen("viewer", READY);
    assert.equal(plain.container.querySelectorAll("[role='note']").length, 0);
    plain.unmount();
    const a = analysisOf({ audience: null, fewPosts: true, captionsMissing: true, text: { ...analysisOf().text, audience: null }, stats: { ...analysisOf().stats, postsAnalyzed: 3 } });
    const { container, unmount } = await screen("viewer", { analysis: a, remainingToday: 3, running: false });
    const notes = [...container.querySelectorAll("[role='note']")].map((n) => n.textContent);
    assert.equal(notes.length, 3);
    assert.match(notes[0]!, /Gönderi açıklamaları Instagram'dan okunamadı; analiz biyografi, türler ve sayılarla sınırlı\./);
    assert.match(notes[1]!, /Az gönderi, analiz sınırlı\. Hesapta 3 gönderi bulundu/);
    assert.match(notes[2]!, /Kitle bölümü yok\./);
    assert.ok(![...container.querySelectorAll("h3")].some((h) => h.textContent === "Kitle özeti"));
    unmount();
  });

  it("daily limit: the note, the button off; a viewer sees no limit note (AC-8)", async () => {
    const used: CreatorAnalysisResponse = { ...READY, remainingToday: 0 };
    const { container, unmount } = await screen("editor", used);
    assert.match(container.querySelector("[data-testid='analysis-live']")!.textContent!, /Bugünkü 3 analiz hakkı doldu\. Haklar gece 00:00'da \(Türkiye saati\) yenilenir\./);
    assert.equal((button(container, "Analizi yenile") as HTMLButtonElement).disabled, true);
    unmount();
    const viewer = await screen("viewer", used);
    assert.doesNotMatch(viewer.container.textContent!, /hakkı doldu/);
    viewer.unmount();
  });

  it("another analysis running: said, and the button is off (AC-8)", async () => {
    const { container, unmount } = await screen("editor", { ...READY, running: true });
    assert.match(container.querySelector("[data-testid='analysis-live']")!.textContent!, /Bu şirkette bir analiz zaten hazırlanıyor\./);
    assert.equal((button(container, "Analizi yenile") as HTMLButtonElement).disabled, true);
    unmount();
  });

  it("a failure keeps the previous analysis and says so; retry where it helps (AC-8, R-11)", async () => {
    let calls = 0;
    const { container, f, unmount } = await screen("editor", READY, {
      analysis: {
        start: async () => {
          calls++;
          return f.failure(504, "AI_TIMEOUT", "AI zamanında yanıt vermedi.");
        },
      },
    });
    fireEvent.click(button(container, "Analizi yenile")!);
    await tick();
    const alert = container.querySelector("[data-testid='analysis-alert']")!;
    assert.match(alert.textContent!, /Analiz hazırlanamadı\. AI zamanında yanıt vermedi\. Önceki analiz \(15 Ara 2026\) yerinde; hak düşmedi\./);
    assert.match(container.textContent!, /Niş ve ana konular/);
    fireEvent.click(button(alert, "Tekrar dene")!);
    await tick();
    assert.equal(calls, 2);
    unmount();
  });

  it("the answer is lost on the way: the panel reads what the server holds (A-5, review H-1)", async () => {
    const newer: CreatorAnalysisResponse = { analysis: analysisOf({ generatedAt: "2026-12-15T11:58:00Z" }), remainingToday: 1, running: false };
    let state: CreatorAnalysisResponse = READY;
    // the server finished and counted it; the browser only saw the connection drop
    const made = await screen("editor", READY, {
      analysis: {
        get: async () => ({ ok: true, data: state }),
        start: async () => {
          state = newer;
          return { ...made.f.failure(0, "OFFLINE", "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin."), offline: true };
        },
      },
    });
    fireEvent.click(button(made.container, "Analizi yenile")!);
    await tick();
    assert.equal(made.container.querySelector("[data-testid='analysis-alert']")!.textContent, "");
    assert.match(made.container.textContent!, /Bugün kalan: 1 \/ 3/);
    made.unmount();
    // nothing new on the server: the error, but no claim about the previous analysis or the rights
    const lost = await screen("editor", READY, {
      analysis: { start: async () => ({ ...lost.f.failure(0, "OFFLINE", "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin."), offline: true }) },
    });
    fireEvent.click(button(lost.container, "Analizi yenile")!);
    await tick();
    const alert = lost.container.querySelector("[data-testid='analysis-alert']")!;
    assert.match(alert.textContent!, /Analiz hazırlanamadı\. Sunucuya ulaşılamıyor\./);
    assert.doesNotMatch(alert.textContent!, /hak düşmedi|Hak düşmedi|yerinde/);
    assert.ok(lost.f.log.filter((c) => c === "an.get").length >= 2); // read again after the loss
    assert.ok(button(alert, "Tekrar dene"));
    lost.unmount();
    // review 2 L-1: the re-read says the role is gone: the page reads the member again
    let reads = 0;
    const gone = await screen("editor", READY, {
      analysis: {
        get: async () => (++reads === 1 ? { ok: true, data: READY } : gone.f.failure(403, "WORKSPACE_FORBIDDEN", "Bu şirkete erişiminiz yok.")),
        start: async () => ({ ...gone.f.failure(0, "OFFLINE", "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin."), offline: true }),
      },
    });
    fireEvent.click(button(gone.container, "Analizi yenile")!);
    await tick();
    assert.equal(gone.denied(), 1);
    assert.doesNotMatch(gone.container.querySelector("[data-testid='analysis-alert']")!.textContent!, /Sunucuya ulaşılamıyor/);
    gone.unmount();
  });

  it("no posts: the fixed message, no retry; a broken connection reloads the card", async () => {
    const { container, f, unmount } = await screen("editor", EMPTY_ANALYSIS, {
      analysis: { start: async () => f.failure(422, "INSTAGRAM_NO_POSTS", "Hesapta hiç gönderi yok. Analiz için en az bir gönderi gerekir.") },
    });
    fireEvent.click(button(container, "Analizi başlat")!);
    await tick();
    const alert = container.querySelector("[data-testid='analysis-alert']")!;
    assert.match(alert.textContent!, /Hesapta hiç gönderi yok\./);
    assert.equal(button(alert, "Tekrar dene"), undefined);
    unmount();
    const broken = await screen("editor", EMPTY_ANALYSIS, {
      analysis: { start: async () => broken.f.failure(409, "INSTAGRAM_BROKEN", "Instagram bağlantısı koptu. Yeniden bağlayın.") },
    });
    fireEvent.click(button(broken.container, "Analizi başlat")!);
    await tick();
    assert.equal(broken.f.log.filter((c) => c === "ig.get").length, 2);
    broken.unmount();
  });

  it("a role taken away meanwhile: the panel asks the page to read the member again", async () => {
    const v = await screen("editor", EMPTY_ANALYSIS, {
      analysis: { start: async () => v.f.failure(403, "ROLE_FORBIDDEN", "Bu işlem için yetkiniz yok.") },
    });
    fireEvent.click(button(v.container, "Analizi başlat")!);
    await tick();
    assert.equal(v.denied(), 1);
    v.unmount();
  });
});

describe("Creator x Marka — the brands below the analysis (spec 0019)", () => {
  it("the brand list sits under the analysis; a brand opens on the Markalar tab", async () => {
    const f = fakeCreator(igConnection(), READY, {}, [{ id: "b1", name: "Lumen Kozmetik", proposalAt: null, basedOnPreviousAnalysis: false }]);
    const opened: string[] = [];
    const v = render(
      React.createElement(CreatorPanel, { workspace: wsOf("viewer"), onDenied: noop, igApi: f.igApi, analysisApi: f.analysisApi, discoveryApi: f.discoveryApi, navigate: noop, now: NOW, onOpenBrand: (id: string) => opened.push(id) }),
    );
    const list = await findByTestId(v.container, "creator-brands");
    const analysis = await findByTestId(v.container, "creator-analysis");
    assert.ok(analysis.compareDocumentPosition(list) & 4); // DOCUMENT_POSITION_FOLLOWING: the list comes after
    await tick();
    fireEvent.click(button(list, "Lumen Kozmetik")!);
    assert.deepEqual(opened, ["b1"]);
    v.unmount();
  });
});

describe("Creator x Marka — brand discovery in the analysis (spec 0020)", () => {
  it("the analysis's categories become the discovery section; a found brand opens the filled-in form (AC-7)", async () => {
    const f = fakeCreator(igConnection(), READY);
    const drafts: unknown[] = [];
    const v = render(
      React.createElement(CreatorPanel, { workspace: wsOf("editor"), onDenied: noop, igApi: f.igApi, analysisApi: f.analysisApi, discoveryApi: f.discoveryApi, navigate: noop, now: NOW, onAddDiscovered: (d: unknown) => drafts.push(d) }),
    );
    const analysis = await findByTestId(v.container, "creator-analysis");
    const section = await findByTestId(analysis, "category-discovery");
    await tick();
    const rows = [...section.querySelectorAll("[data-testid='discovery-category'] h3")].map((h) => h.textContent);
    assert.deepEqual(rows, ["Kahvaltılık ürünler", "Kahve"]);
    fireEvent.click([...section.querySelectorAll("button")].find((b) => b.textContent?.startsWith("Marka bul"))!);
    await tick();
    assert.deepEqual(f.discovery.searched, ["Kahvaltılık ürünler"]);
    fireEvent.click([...section.querySelectorAll("button")].find((b) => b.textContent?.startsWith("Marka olarak ekle"))!);
    assert.deepEqual(drafts, [{ name: "Atlas Aktif", instagram: "atlasaktif", website: "https://atlasaktif.example", category: "Kahvaltılık ürünler" }]);
    v.unmount();
  });
});
