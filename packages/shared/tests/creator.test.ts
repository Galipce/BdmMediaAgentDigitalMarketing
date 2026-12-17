import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  CREATOR_REASON_MESSAGES,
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
      }).success,
      true,
    );
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, status: "expired" }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, accessToken: "x" }).success, false);
    assert.equal(InstagramConnectionSchema.safeParse({ ...LINKED, igUserId: "1" }).success, false);
  });

  test("callback results (AC-1)", () => {
    for (const r of ["connected", "denied", "not_professional", "missing_permission", "many_accounts", "failed"]) {
      assert.equal(InstagramReturnSchema.safeParse(r).success, true, r);
    }
    assert.equal(InstagramReturnSchema.safeParse("ok").success, false);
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
