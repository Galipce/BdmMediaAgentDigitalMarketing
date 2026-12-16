// Spec 0018 web tests: an Instagram connection, a creator analysis and in-memory APIs. Not a test file.
import type { CreatorAnalysis, CreatorAnalysisResponse, InstagramConnection } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";
import type { CreatorApi, InstagramApi } from "../src/lib/creator-client.ts";

export function igConnection(extra: Partial<InstagramConnection> = {}): InstagramConnection {
  return {
    status: "linked",
    username: "thedidivibe",
    linkedBy: "ayse@ornek.com",
    linkedAt: "2026-12-15T11:20:00Z",
    linkedByActive: true,
    accessExpiresAt: "2027-02-13T11:20:00Z",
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
export function fakeCreator(start: InstagramConnection, analysis: CreatorAnalysisResponse = EMPTY_ANALYSIS, overrides: Record<string, unknown> = {}) {
  let current = start;
  let state = analysis;
  const log: string[] = [];
  const igApi = {
    get: async () => {
      log.push("ig.get");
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
    ...(overrides.analysis as object),
  };
  return { igApi: igApi as unknown as InstagramApi, analysisApi: analysisApi as unknown as CreatorApi, log, failure };
}
