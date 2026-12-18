import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  CategoryDiscoverySchema,
  DISCOVERY_BRANDS_MAX,
  DISCOVERY_DAILY_LIMIT,
  DISCOVERY_REASON_MESSAGES,
  DISCOVERY_TIMEOUT_SECONDS,
  DiscoveredBrandSchema,
  DiscoveryReasonCodeSchema,
  DiscoveryRequestSchema,
  DiscoveryResponseSchema,
  BrandProposalResponseSchema,
  BrandProposalSchema,
  CREATOR_REASON_MESSAGES,
  CreatorBrandsResponseSchema,
  PROPOSAL_DAILY_LIMIT,
  PROPOSAL_REASON_MESSAGES,
  PROPOSAL_TIMEOUT_SECONDS,
  ProposalReasonCodeSchema,
  CreatorAnalysisResponseSchema,
  CreatorAnalysisSchema,
  CreatorReasonCodeSchema,
  InstagramConnectionSchema,
  InstagramReturnSchema,
  instagramExpiryWarning,
} from "../src/schemas/creator.ts";

const LINKED = {
  status: "linked",
  username: "thedidivibe",
  linkedBy: "sahip@ornek.com",
  linkedAt: "2026-12-15T11:20:00Z",
  linkedByActive: true,
  accessExpiresAt: "2027-02-13T11:20:00Z",
  pageName: null,
  followers: null,
  countsUnavailable: false,
} as const;

const ANALYSIS = {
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
    audience: "25–34 yaş arası, büyük şehirlerde.",
    categories: ["Kahvaltılık ürünler", "Kahve"],
  },
  audience: {
    age: [{ label: "25-34", percent: 46 }],
    gender: [{ label: "Kadın", percent: 71 }],
    country: [{ label: "TR", percent: 88 }],
    city: [{ label: "İstanbul", percent: 41 }],
  },
  topPosts: [
    {
      rank: 1,
      type: "reels",
      postedAt: "2026-11-03T09:00:00Z",
      engagement: 4210,
      permalink: "https://www.instagram.com/reel/ABC/",
      why: "İlk saniyede sonucu gösteren açılış.",
    },
  ],
};

describe("Spec 0018 Instagram connection schemas", () => {
  test("the three states; no access field is accepted (AC-3)", () => {
    assert.equal(InstagramConnectionSchema.safeParse(LINKED).success, true);
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, status: "broken" }).success, true);
    assert.equal(
      InstagramConnectionSchema.safeParse({
        status: "not_linked",
        username: null,
        linkedBy: null,
        linkedAt: null,
        linkedByActive: false,
        accessExpiresAt: null,
        pageName: null,
        followers: null,
        countsUnavailable: false,
      }).success,
      true,
    );
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, status: "expired" }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, accessToken: "x" }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, igUserId: "1" }).success, false);
  });

  test("callback results (AC-1)", () => {
    for (const r of ["connected", "denied", "not_professional", "missing_permission", "many_accounts", "failed",
      "none_selected", "account_elsewhere", "busy"]) {
      assert.equal(InstagramReturnSchema.safeParse(r).success, true, r);
    }
    assert.equal(InstagramReturnSchema.safeParse("ok").success, false);
    // spec 0022 Revision 2 (R-5): an extra permission no longer refuses the connection
    assert.equal(InstagramReturnSchema.safeParse("permission_not_allowed").success, false);
  });

  test("spec 0022: page, counts read on the screen, counts unavailable; never a token or page id (AC-1, AC-6, AC-10)", () => {
    const both = { ...LINKED, pageName: "Badem Kahvaltı Evi", followers: { instagram: 18400, page: 2350 } };
    assert.equal(InstagramConnectionSchema.safeParse(both).success, true);
    const pageOnly = { ...both, username: null, followers: { instagram: null, page: null }, countsUnavailable: true };
    assert.equal(InstagramConnectionSchema.safeParse(pageOnly).success, true);
    assert.equal(InstagramConnectionSchema.safeParse({ ...both, followers: { instagram: -1, page: 0 } }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...both, followers: { instagram: 1, page: 2, reach: 3 } }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...both, pageId: "102030" }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...both, pageToken: "x" }).success, false);
    const { countsUnavailable: _omit, ...withoutFlag } = both;
    assert.equal(InstagramConnectionSchema.safeParse(withoutFlag).success, false);
  });

  test("expiry warning: under 10 days on a linked connection only (G-3)", () => {
    const at = (iso: string) => ({ ...LINKED, accessExpiresAt: iso });
    const now = new Date("2026-12-15T12:00:00Z");
    assert.equal(instagramExpiryWarning(at("2026-12-25T11:59:00Z"), now), true);
    assert.equal(instagramExpiryWarning(at("2026-12-25T12:01:00Z"), now), false);
    assert.equal(instagramExpiryWarning(at("2026-12-14T12:00:00Z"), now), true);
    assert.equal(instagramExpiryWarning({ ...at("2026-12-16T00:00:00Z"), status: "broken" }, now), false);
    assert.equal(instagramExpiryWarning({ ...LINKED, accessExpiresAt: null }, now), false);
    assert.equal(instagramExpiryWarning(at("not a date"), now), false);
  });
});

describe("Spec 0018 creator analysis schemas", () => {
  test("a full analysis is accepted; raw captions and post ids are not (AC-4, AC-7)", () => {
    assert.equal(CreatorAnalysisSchema.safeParse(ANALYSIS).success, true);
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, captions: ["x"] }).success, false);
    const top = { ...ANALYSIS.topPosts[0], id: "179" };
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, topPosts: [top] }).success, false);
    const top2 = { ...ANALYSIS.topPosts[0], caption: "metin" };
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, topPosts: [top2] }).success, false);
  });

  test("no audience section and the few-posts note (AC-5, G-6)", () => {
    const parsed = CreatorAnalysisSchema.safeParse({
      ...ANALYSIS,
      audience: null,
      fewPosts: true,
      text: { ...ANALYSIS.text, audience: null },
    });
    assert.equal(parsed.success, true);
  });

  test("captions missing is its own flag (R-7a)", () => {
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, captionsMissing: true }).success, true);
    const { captionsMissing: _omit, ...without } = ANALYSIS;
    assert.equal(CreatorAnalysisSchema.safeParse(without).success, false);
  });

  test("bounds: at most 5 top posts, ranks 1–5, a format needs a post", () => {
    const six = Array.from({ length: 6 }, (_, i) => ({ ...ANALYSIS.topPosts[0], rank: Math.min(i + 1, 5) }));
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, topPosts: six }).success, false);
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, topPosts: [] }).success, false);
    const rank6 = { ...ANALYSIS.topPosts[0], rank: 6 };
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, topPosts: [rank6] }).success, false);
    const stats = { ...ANALYSIS.stats, formats: [{ type: "reels", posts: 0, avgEngagement: 0 }] };
    assert.equal(CreatorAnalysisSchema.safeParse({ ...ANALYSIS, stats }).success, false);
  });

  test("response: remaining 0–3 and the running flag (AC-8)", () => {
    const ok = { analysis: null, remainingToday: 3, running: false };
    assert.equal(CreatorAnalysisResponseSchema.safeParse(ok).success, true);
    assert.equal(CreatorAnalysisResponseSchema.safeParse({ ...ok, remainingToday: 4 }).success, false);
    assert.equal(CreatorAnalysisResponseSchema.safeParse({ ...ok, remainingToday: -1 }).success, false);
    assert.equal(CreatorAnalysisResponseSchema.safeParse({ ...ok, analysis: ANALYSIS, running: true }).success, true);
  });

  test("every reason code has its own Turkish message (R-11)", () => {
    const messages = new Set<string>();
    for (const code of CreatorReasonCodeSchema.options) {
      const m = CREATOR_REASON_MESSAGES[code];
      assert.ok(m && m.length > 0, code);
      messages.add(m);
    }
    assert.equal(messages.size, CreatorReasonCodeSchema.options.length);
  });
});

const PROPOSAL = {
  generatedAt: "2026-12-16T11:05:00Z",
  generatedBy: "ayse@ornek.com",
  analysisGeneratedAt: "2026-12-14T09:00:00Z",
  basedOnPreviousAnalysis: false,
  fit: "Kitlenin %46'sı 25–34 yaşta; markanın hedef kitlesiyle örtüşüyor.",
  ideas: [
    { title: "3 adımlık sabah rutini", detail: "Serumu gerçek bir sabah akışında göster." },
    { title: "İçindekiler okuma", detail: "Etiketi birlikte oku." },
    { title: "4 hafta sonra", detail: "Aynı ışıkta önce/sonra." },
  ],
  format: "4 haftada 3 Reels/video + 1 carousel",
  metrics: ["Gönderi başına etkileşim", "Kaydetme sayısı", "Profil ziyareti"],
};

describe("Spec 0019 collaboration proposal schemas", () => {
  test("four sections: exactly 3 ideas, 2–4 metrics (AC-2)", () => {
    const ok = (p: unknown) => BrandProposalSchema.safeParse(p).success;
    assert.equal(ok(PROPOSAL), true);
    assert.equal(ok({ ...PROPOSAL, ideas: PROPOSAL.ideas.slice(0, 2) }), false);
    assert.equal(ok({ ...PROPOSAL, ideas: [...PROPOSAL.ideas, PROPOSAL.ideas[0]] }), false);
    assert.equal(ok({ ...PROPOSAL, metrics: PROPOSAL.metrics.slice(0, 2) }), true);
    assert.equal(ok({ ...PROPOSAL, metrics: PROPOSAL.metrics.slice(0, 1) }), false);
    assert.equal(ok({ ...PROPOSAL, metrics: [...PROPOSAL.metrics, "Erişim"] }), true);
    assert.equal(ok({ ...PROPOSAL, metrics: [...PROPOSAL.metrics, "Erişim", "Yorum"] }), false);
    assert.equal(ok({ ...PROPOSAL, fit: "" }), false);
  });

  test("there is no price, budget or fee field (R-5)", () => {
    for (const field of ["price", "budget", "fee"]) {
      assert.equal(BrandProposalSchema.safeParse({ ...PROPOSAL, [field]: "5000 TL" }).success, false, field);
    }
  });

  test("response: remaining 0–10, the analysis date and the old-analysis flag (AC-3, AC-5)", () => {
    const base = { proposal: null, analysisGeneratedAt: null, analysisOld: false, remainingToday: 10, running: false };
    assert.equal(BrandProposalResponseSchema.safeParse(base).success, true);
    assert.equal(BrandProposalResponseSchema.safeParse({ ...base, remainingToday: 11 }).success, false);
    assert.equal(BrandProposalResponseSchema.safeParse({ ...base, remainingToday: -1 }).success, false);
    assert.equal(PROPOSAL_DAILY_LIMIT, 10);
    assert.equal(PROPOSAL_TIMEOUT_SECONDS, 60);
    const full = { ...base, proposal: PROPOSAL, analysisGeneratedAt: "2026-12-14T09:00:00Z", analysisOld: true };
    assert.equal(BrandProposalResponseSchema.safeParse(full).success, true);
  });

  test("the tab's brand list rows (AC-11)", () => {
    const row = { id: "b1", name: "Lumen", proposalAt: null, basedOnPreviousAnalysis: false };
    assert.equal(CreatorBrandsResponseSchema.safeParse({ brands: [row] }).success, true);
    assert.equal(CreatorBrandsResponseSchema.safeParse({ brands: [{ ...row, note: "x" }] }).success, false);
  });

  test("fixed messages; every model failure reads the same and says no slot was used (R-10)", () => {
    for (const code of ProposalReasonCodeSchema.options) {
      assert.ok(PROPOSAL_REASON_MESSAGES[code].length > 0, code);
    }
    const failures = ["AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT"] as const;
    const texts = new Set(failures.map((c) => PROPOSAL_REASON_MESSAGES[c]));
    assert.equal(texts.size, 1);
    assert.match([...texts][0], /Günlük hakkınızdan düşülmedi/);
    assert.equal(PROPOSAL_REASON_MESSAGES.ANALYSIS_MISSING.startsWith("Önce creator analizini başlatın"), true);
    assert.equal(PROPOSAL_REASON_MESSAGES.PROPOSAL_RUNNING.startsWith("Bu marka için öneri hazırlanıyor"), true);
  });
});

const FOUND = {
  name: "Atlas Aktif",
  instagram: "atlasaktif",
  website: "https://atlasaktif.example",
  why: "Kadınlara yönelik tayt üretiyor; creator iş birlikleri yapıyor.",
  sources: ["https://atlasaktif.example/hakkimizda"],
  existingBrandId: null,
};

describe("Spec 0020 brand discovery schemas", () => {
  test("a found brand: https site and 1–3 https sources; Instagram by the brand rule or none (AC-1, G-3, G-7)", () => {
    const ok = (b: unknown) => DiscoveredBrandSchema.safeParse(b).success;
    assert.equal(ok(FOUND), true);
    assert.equal(ok({ ...FOUND, instagram: null }), true);
    assert.equal(ok({ ...FOUND, instagram: "@atlasaktif" }), false);
    assert.equal(ok({ ...FOUND, instagram: "atlas aktif" }), false);
    assert.equal(ok({ ...FOUND, website: "http://atlasaktif.example" }), false);
    assert.equal(ok({ ...FOUND, sources: [] }), false);
    assert.equal(ok({ ...FOUND, sources: ["http://x.example"] }), false);
    assert.equal(ok({ ...FOUND, sources: ["https://a.example", "https://b.example", "https://c.example"] }), true);
    assert.equal(ok({ ...FOUND, sources: ["https://a.example", "https://b.example", "https://c.example", "https://d.example"] }), false);
    assert.equal(ok({ ...FOUND, why: "" }), false);
    assert.equal(ok({ ...FOUND, email: "pr@atlasaktif.example" }), false); // no contact data (spec out of scope)
  });

  test("a category's last result: 1–5 brands, who and when (AC-5)", () => {
    const result = { generatedAt: "2026-12-17T07:20:00Z", generatedBy: "ayse@ornek.com", brands: [FOUND] };
    const row = { category: "Spor giyim ve tayt", result, running: false };
    assert.equal(CategoryDiscoverySchema.safeParse(row).success, true);
    assert.equal(CategoryDiscoverySchema.safeParse({ ...row, result: null, running: true }).success, true);
    assert.equal(CategoryDiscoverySchema.safeParse({ ...row, result: { ...result, brands: [] } }).success, false);
    const six = Array.from({ length: DISCOVERY_BRANDS_MAX + 1 }, (_, i) => ({ ...FOUND, name: `M${i}` }));
    assert.equal(CategoryDiscoverySchema.safeParse({ ...row, result: { ...result, brands: six } }).success, false);
  });

  test("response: remaining 0–10; request names one category (AC-3)", () => {
    assert.equal(DISCOVERY_DAILY_LIMIT, 10);
    assert.equal(DISCOVERY_TIMEOUT_SECONDS, 90);
    assert.equal(DiscoveryResponseSchema.safeParse({ categories: [], remainingToday: 10 }).success, true);
    assert.equal(DiscoveryResponseSchema.safeParse({ categories: [], remainingToday: 11 }).success, false);
    assert.equal(DiscoveryRequestSchema.safeParse({ category: "Kahve" }).success, true);
    assert.equal(DiscoveryRequestSchema.safeParse({ category: "" }).success, false);
    assert.equal(DiscoveryRequestSchema.safeParse({ category: "Kahve", query: "x" }).success, false);
  });

  test("fixed messages; every model or search failure reads the same and says no slot was used (R-6)", () => {
    for (const code of DiscoveryReasonCodeSchema.options) {
      assert.ok(DISCOVERY_REASON_MESSAGES[code].length > 0, code);
    }
    const failures = ["AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT"] as const;
    const texts = new Set(failures.map((c) => DISCOVERY_REASON_MESSAGES[c]));
    assert.equal(texts.size, 1);
    assert.equal([...texts][0], "Marka araması yapılamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin.");
    assert.match(DISCOVERY_REASON_MESSAGES.DISCOVERY_NO_RESULTS, /Günlük hakkınızdan düşülmedi/);
    assert.equal(DISCOVERY_REASON_MESSAGES.DISCOVERY_RUNNING, "Bu kategoride marka araması sürüyor. Bitince sayfayı yenileyin.");
  });
});
