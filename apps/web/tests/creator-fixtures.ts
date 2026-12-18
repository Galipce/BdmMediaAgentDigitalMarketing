// Spec 0018 web tests: an Instagram connection, a creator analysis and in-memory APIs. Not a test file.
import type { BrandProposal, BrandProposalResponse, CreatorAnalysis, CreatorAnalysisResponse, CreatorBrandRow, DiscoveredBrand, DiscoveryResponse, InstagramConnection } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";
import type { CreatorApi, DiscoveryApi, InstagramApi, ProposalApi } from "../src/lib/creator-client.ts";

export function igConnection(extra: Partial<InstagramConnection> = {}): InstagramConnection {
  return {
    status: "linked",
    username: "thedidivibe",
    linkedBy: "ayse@ornek.com",
    linkedAt: "2026-12-15T11:20:00Z",
    linkedByActive: true,
    accessExpiresAt: "2027-02-13T11:20:00Z",
    // spec 0022 (plan A-1): no page, counts not read
    pageName: null,
    followers: null,
    countsUnavailable: false,
    ...extra,
  };
}

export const IG_NOT_LINKED = igConnection({ status: "not_linked", username: null, linkedBy: null, linkedAt: null, linkedByActive: false, accessExpiresAt: null });

export function analysisOf(extra: Partial<CreatorAnalysis> = {}): CreatorAnalysis {
  return {
    generatedAt: "2026-12-15T11:32:00Z",
    generatedBy: "ayse@ornek.com",
    periodStart: "2026-09-12T08:00:00Z",
    periodEnd: "2026-12-14T19:00:00Z",
    stats: {
      followers: 18400,
      postsAnalyzed: 50,
      reach30d: 212000,
      avgEngagement: 1240,
      formats: [
        { type: "reels", posts: 22, avgEngagement: 1870 },
        { type: "carousel", posts: 16, avgEngagement: 1010 },
        { type: "image", posts: 12, avgEngagement: 520 },
      ],
    },
    fewPosts: false,
    captionsMissing: false,
    text: {
      niche: "Ev yapımı kahvaltı ve hafta sonu keşifleri.",
      topics: ["Kahvaltı tarifleri", "Mekân önerileri"],
      tone: "Samimi ve kısa cümleli.",
      audience: "Kitle ağırlıkla genç yetişkin kadınlar.",
      categories: ["Kahvaltılık ürünler", "Kahve"],
    },
    audience: {
      age: [{ label: "25-34", percent: 46 }],
      gender: [{ label: "Kadın", percent: 71 }],
      country: [{ label: "TR", percent: 88 }],
      city: [{ label: "Istanbul, Istanbul Province", percent: 41 }],
    },
    topPosts: [
      { rank: 1, type: "reels", postedAt: "2026-11-03T09:00:00Z", engagement: 4210, permalink: "https://www.instagram.com/reel/A1/", why: "İlk saniyede sonucu gösteren açılış." },
      { rank: 2, type: "carousel", postedAt: "2026-10-19T09:00:00Z", engagement: 3380, permalink: "https://www.instagram.com/p/A2/", why: "Kaydetmeye uygun liste." },
    ],
    ...extra,
  };
}

export const EMPTY_ANALYSIS: CreatorAnalysisResponse = { analysis: null, remainingToday: 3, running: false };

/** In-memory Instagram and analysis APIs; `log` records the calls; each method can be overridden. */
export function fakeCreator(
  start: InstagramConnection,
  analysis: CreatorAnalysisResponse = EMPTY_ANALYSIS,
  overrides: Record<string, unknown> = {},
  brands: CreatorBrandRow[] = [],
) {
  let current = start;
  let state = analysis;
  const log: string[] = [];
  const igApi = {
    get: async (_ws?: string, opts: { counts?: boolean } = {}) => {
      log.push(opts.counts ? "ig.get.counts" : "ig.get");
      return { ok: true, data: { connection: current } };
    },
    connect: async () => {
      log.push("ig.connect");
      return { ok: true, data: { authorizationUrl: "https://www.facebook.com/dialog/oauth?client_id=1&config_id=2&state=s1" } };
    },
    remove: async () => {
      log.push("ig.remove");
      current = IG_NOT_LINKED;
      state = EMPTY_ANALYSIS;
      return { ok: true, data: { connection: current } };
    },
    ...(overrides.ig as object),
  };
  const analysisApi = {
    get: async () => {
      log.push("an.get");
      return { ok: true, data: state };
    },
    start: async () => {
      log.push("an.start");
      state = { analysis: analysisOf(), remainingToday: Math.max(0, state.remainingToday - 1), running: false };
      return { ok: true, data: state };
    },
    // spec 0019: the tab's brand list
    brands: async () => {
      log.push("an.brands");
      return { ok: true, data: { brands } };
    },
    ...(overrides.analysis as object),
  };
  // spec 0020: the categories of the analysis with no search yet
  const discovery = fakeDiscovery(discoveryState(state.analysis?.text.categories ?? []), (overrides.discovery as Record<string, unknown>) ?? {}, log);
  return { igApi: igApi as unknown as InstagramApi, analysisApi: analysisApi as unknown as CreatorApi, discoveryApi: discovery.api, discovery, log, failure };
}

// --- spec 0019: a brand's collaboration proposal ----------------------------------------------------

export function proposalOf(extra: Partial<BrandProposal> = {}): BrandProposal {
  return {
    generatedAt: "2026-12-16T11:05:00Z",
    generatedBy: "ayse@ornek.com",
    analysisGeneratedAt: "2026-12-14T09:00:00Z",
    basedOnPreviousAnalysis: false,
    fit: "Kitlenin %46'sı 25–34 yaşta ve %71'i kadın; Lumen'in hedef kitlesiyle örtüşüyor.",
    ideas: [
      { title: "3 adımlık sabah rutini", detail: "serumu gerçek bir sabah akışında, 30 saniyede göster." },
      { title: "İçindekiler okuma", detail: "etiketi birlikte oku; \"vegan\" ve \"hayvan deneyi yok\" ne demek." },
      { title: "4 hafta sonra", detail: "aynı ışıkta önce/sonra, abartısız." },
    ],
    format: "4 haftada 3 Reels/video + 1 carousel",
    metrics: ["Gönderi başına etkileşim", "Kaydetme sayısı", "Profil ziyareti"],
    ...extra,
  };
}

export function proposalState(extra: Partial<BrandProposalResponse> = {}): BrandProposalResponse {
  return { proposal: null, analysisGeneratedAt: "2026-12-14T09:00:00Z", analysisOld: false, remainingToday: 10, running: false, ...extra };
}

/** An in-memory proposal API: `prepare` answers `next` (a new proposal by default) or a failure. */
export function fakeProposal(start: BrandProposalResponse, overrides: Record<string, unknown> = {}) {
  let state = start;
  const log: string[] = [];
  const api = {
    get: async () => {
      log.push("get");
      return { ok: true, data: state };
    },
    prepare: async () => {
      log.push("prepare");
      state = { ...state, proposal: proposalOf(), remainingToday: Math.max(0, state.remainingToday - 1), running: false };
      return { ok: true, data: state };
    },
    ...overrides,
  };
  return { api: api as unknown as ProposalApi, log, set: (s: BrandProposalResponse) => (state = s) };
}

// --- spec 0020: brand discovery per category ---------------------------------------------------------

export function foundBrand(extra: Partial<DiscoveredBrand> = {}): DiscoveredBrand {
  return {
    name: "Atlas Aktif",
    instagram: "atlasaktif",
    website: "https://atlasaktif.example",
    why: "Kadınlara yönelik tayt üretiyor; Instagram'da creator iş birlikleri yapıyor.",
    sources: ["https://atlasaktif.example/hakkimizda", "https://haber.example/atlas-aktif"],
    existingBrandId: null,
    ...extra,
  };
}

export function discoveryState(categories: string[], extra: Partial<DiscoveryResponse> = {}): DiscoveryResponse {
  return { categories: categories.map((category) => ({ category, result: null, running: false })), remainingToday: 10, ...extra };
}

export function fakeDiscovery(start: DiscoveryResponse, overrides: Record<string, unknown> = {}, log: string[] = []) {
  let state = start;
  const searched: string[] = [];
  const api = {
    get: async () => {
      log.push("dc.get");
      return { ok: true, data: state };
    },
    search: async (_ws: string, category: string) => {
      log.push("dc.search");
      searched.push(category);
      state = {
        remainingToday: Math.max(0, state.remainingToday - 1),
        categories: state.categories.map((c) =>
          c.category === category
            ? { ...c, running: false, result: { generatedAt: "2026-12-17T07:20:00Z", generatedBy: "ayse@ornek.com", brands: [foundBrand(), foundBrand({ name: "Nefes Studio Wear", instagram: "nefes.studio", website: "https://nefesstudio.example", sources: ["https://nefesstudio.example"], existingBrandId: "b7" })] } }
            : c,
        ),
      };
      return { ok: true, data: state };
    },
    ...overrides,
  };
  return { api: api as unknown as DiscoveryApi, searched, set: (s: DiscoveryResponse) => (state = s) };
}

