import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  BRAND_LIMITS,
  BRAND_PROFILE_FIELDS,
  BRAND_PROFILE_LABELS,
  BRAND_STAGES,
  BRAND_STAGE_LABELS,
  BrandEditSchema,
  BrandInputSchema,
  BrandSchema,
  BrandStageInputSchema,
} from "../src/schemas/brands.ts";

const ok = (b: unknown) => BrandInputSchema.safeParse(b).success;

describe("Spec 0012 brand schemas (AC-3)", () => {
  test("name 1 and 80 accepted; empty, blank and 81 rejected", () => {
    assert.equal(ok({ name: "a" }), true);
    assert.equal(ok({ name: "a".repeat(80) }), true);
    assert.equal(ok({ name: "" }), false);
    assert.equal(ok({ name: "   " }), false);
    assert.equal(ok({ name: "a".repeat(81) }), false);
  });

  test("instagram: 30 accepted, 31, spaces and other characters rejected, a leading @ allowed", () => {
    assert.equal(ok({ name: "a", instagram: "a".repeat(30) }), true);
    assert.equal(ok({ name: "a", instagram: "@" + "a".repeat(30) }), true);
    assert.equal(ok({ name: "a", instagram: "a".repeat(31) }), false);
    assert.equal(ok({ name: "a", instagram: "lavanta kozmetik" }), false);
    assert.equal(ok({ name: "a", instagram: "lavanta-kozmetik" }), false);
    assert.equal(ok({ name: "a", instagram: "lavanta.kozmetik_1" }), true);
    assert.equal(ok({ name: "a", instagram: "" }), true);
  });

  test("e-mail never carries mailto: parameters or extra recipients (review round 1 L-1)", () => {
    for (const bad of ["a@b.co?bcc=x@y.co", "a@b.co&body=x", "a#x@b.co", "a%40@b.co", "a/b@c.co", "a@b.co,c@d.co", "a@b.co;c@d.co"]) {
      assert.equal(ok({ name: "a", email: bad }), false, bad);
    }
    assert.equal(ok({ name: "a", email: "pr.ekip+marka@lavanta-ornek.com.tr" }), true);
  });

  test("each mailto: character alone, with a single @ (review round 2 Low-2)", () => {
    for (const bad of ["pr@lavanta.com?subject=x", "pr@lavanta.com,ekip.com", "pr@lavanta.com;ekip.com", "pr@lavanta.com&x", "pr@lavanta.com#x", "pr@lavanta.com%20", "pr@lavanta.com/x"]) {
      assert.equal(ok({ name: "a", email: bad }), false, bad);
    }
  });

  test("e-mail 254 and website 2048 accepted at the limit (verify round 1 G-5)", () => {
    assert.equal(ok({ name: "a", email: "a".repeat(244) + "@ornek.com" }), true);
    assert.equal(ok({ name: "a", email: "a".repeat(245) + "@ornek.com" }), false);
    assert.equal(ok({ name: "a", website: "https://" + "a".repeat(2036) + ".com" }), true);
    assert.equal(ok({ name: "a", website: "https://" + "a".repeat(2037) + ".com" }), false);
  });

  test("email, website, category 40/41, note 2000/2001", () => {
    assert.equal(ok({ name: "a", email: "pr@lavanta-ornek.com" }), true);
    assert.equal(ok({ name: "a", email: "pr@lavanta" }), false);
    assert.equal(ok({ name: "a", website: "https://lavanta-ornek.com" }), true);
    assert.equal(ok({ name: "a", website: "http://lavanta-ornek.com/yaz" }), true);
    assert.equal(ok({ name: "a", website: "lavanta-ornek.com" }), false);
    assert.equal(ok({ name: "a", website: "javascript:alert(1)" }), false);
    assert.equal(ok({ name: "a", category: "k".repeat(40) }), true);
    assert.equal(ok({ name: "a", category: "k".repeat(41) }), false);
    assert.equal(ok({ name: "a", note: "n".repeat(2000) }), true);
    assert.equal(ok({ name: "a", note: "n".repeat(2001) }), false);
  });

  test("null is never a value; unknown fields are rejected; edit has no stage", () => {
    for (const field of ["name", "instagram", "email", "website", "category", "note", "stage"]) {
      assert.equal(ok({ name: "a", [field]: null }), false, field);
    }
    assert.equal(ok({ name: "a", workspaceId: "x" }), false);
    assert.equal(BrandEditSchema.safeParse({ stage: "agreed" }).success, false);
    assert.equal(BrandEditSchema.safeParse({ note: "yeni not" }).success, true);
  });

  test("six fixed stages in order with Turkish labels; a stage change names the expected stage", () => {
    assert.deepEqual(
      BRAND_STAGES.map((s) => BRAND_STAGE_LABELS[s]),
      ["Aday", "İletişime geçildi", "Görüşülüyor", "Anlaşıldı", "Tamamlandı", "Olumsuz"],
    );
    assert.equal(BrandStageInputSchema.safeParse({ to: "agreed", expectedStage: "negotiating" }).success, true);
    assert.equal(BrandStageInputSchema.safeParse({ to: "agreed" }).success, false);
    assert.equal(BrandStageInputSchema.safeParse({ to: "won", expectedStage: "candidate" }).success, false);
  });
});

describe("Spec 0019 brand fields (AC-1)", () => {
  test("product, audience, tone: 300 accepted, 301 rejected, trimmed before counting, empty clears", () => {
    for (const field of ["product", "audience", "tone"] as const) {
      assert.equal(ok({ name: "a", [field]: "x".repeat(300) }), true, field);
      assert.equal(ok({ name: "a", [field]: "x".repeat(301) }), false, field);
      assert.equal(ok({ name: "a", [field]: ` ${"x".repeat(300)} ` }), true, field);
      assert.equal(ok({ name: "a", [field]: "" }), true, field);
      assert.equal(ok({ name: "a", [field]: null }), false, field);
      assert.equal(BrandEditSchema.safeParse({ [field]: "x".repeat(300) }).success, true, field);
      assert.equal(BrandEditSchema.safeParse({ [field]: "x".repeat(301) }).success, false, field);
    }
    const parsed = BrandEditSchema.parse({ product: "  Vegan cilt bakımı  " });
    assert.equal(parsed.product, "Vegan cilt bakımı");
  });

  test("the three fields carry their Turkish labels and a 300 limit", () => {
    assert.deepEqual(
      BRAND_PROFILE_FIELDS.map((f) => BRAND_PROFILE_LABELS[f]),
      ["Ürün/hizmet", "Hedef kitle", "Marka tonu ve değerleri"],
    );
    assert.deepEqual([BRAND_LIMITS.productMax, BRAND_LIMITS.audienceMax, BRAND_LIMITS.toneMax], [300, 300, 300]);
  });

  test("a brand answer from before 0019 still reads, the fields default to empty", () => {
    const brand = BrandSchema.parse({
      id: "b1",
      name: "Lumen",
      instagram: "",
      category: "",
      stage: "candidate",
      updatedAt: "2026-12-16T10:00:00Z",
      website: "",
      note: "",
      createdAt: "2026-12-16T10:00:00Z",
    });
    assert.deepEqual([brand.product, brand.audience, brand.tone], ["", "", ""]);
  });
});
