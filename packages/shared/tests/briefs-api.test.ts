import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  transitionBrief,
  BriefTransitionError,
  type Brief,
  type BriefStatus,
} from "../src/schemas/collab.ts";
import type { UserRole } from "../src/schemas/health.ts";

type FixtureCase = {
  name: string;
  brief: { status: BriefStatus; assignedCreatorId?: string; deliverableUrl?: string };
  to: BriefStatus;
  actor: { role: UserRole; userId: string };
  payload?: { assignedCreatorId?: string; deliverableUrl?: string };
  expect:
    | { code: string }
    | { status: BriefStatus; assignedCreatorId?: string; deliverableUrl?: string };
};

const here = dirname(fileURLToPath(import.meta.url));
const fixture = JSON.parse(
  readFileSync(join(here, "fixtures", "brief-transitions.json"), "utf8")
) as { cases: FixtureCase[] };

function baseBrief(c: FixtureCase): Brief {
  return {
    id: "brief-1",
    campaignId: "camp-1",
    brandId: "brand-a",
    title: "Fixture brief başlığı",
    description: "Fixture brief açıklaması, on karakterden uzun.",
    category: "tech",
    budgetCents: 10000,
    deadline: "2030-01-01T00:00:00.000Z",
    guidelines: [],
    createdAt: "2026-01-01T00:00:00.000Z",
    updatedAt: "2026-01-01T00:00:00.000Z",
    ...c.brief,
  };
}

describe("Plan 0009 R-2 — brief geçiş vaka tablosu TS kurallarıyla tutarlı", () => {
  test("tabloda en az 30 vaka ve benzersiz adlar var", () => {
    assert.ok(fixture.cases.length >= 30);
    const names = new Set(fixture.cases.map((c) => c.name));
    assert.equal(names.size, fixture.cases.length);
  });

  for (const c of fixture.cases) {
    test(`fixture TS ile tutarlı: ${c.name}`, () => {
      const input = baseBrief(c);
      if ("code" in c.expect) {
        const expectedCode = c.expect.code;
        assert.throws(
          () => transitionBrief(input, c.to, c.actor, c.payload),
          (err: unknown) => err instanceof BriefTransitionError && err.code === expectedCode
        );
      } else {
        const out = transitionBrief(input, c.to, c.actor, c.payload);
        assert.equal(out.status, c.expect.status);
        assert.equal(out.assignedCreatorId, c.expect.assignedCreatorId);
        assert.equal(out.deliverableUrl, c.expect.deliverableUrl);
      }
    });
  }
});

// --- Spec 0009 contract: request/response bodies as services/api sends them ---
import {
  BriefCreateInputSchema,
  BriefEditInputSchema,
  BriefTransitionInputSchema,
  BriefResponseSchema,
  BriefListResponseSchema,
  ApplicantsResponseSchema,
  MyApplicationsResponseSchema,
  BriefApiErrorSchema,
  BriefApiReasonCodeSchema,
  BRIEF_LIMITS,
} from "../src/schemas/briefs-api.ts";

const validCreate = {
  title: "Kış koleksiyonu için dikey tanıtım",
  description: "Yeni kış koleksiyonunu tanıtan doğal ışıkta dikey video.",
  category: "fashion",
  budgetCents: 1_800_000,
  deadline: "2026-12-12T14:00:00Z",
  guidelines: ["İlk 3 saniyede ürünü gösterin"],
};

describe("Spec 0009 — brief API request schemas", () => {
  test("geçerli oluşturma gövdesi kabul edilir; yerel saat ofsetle gönderilir", () => {
    assert.equal(BriefCreateInputSchema.safeParse(validCreate).success, true);
    assert.equal(
      BriefCreateInputSchema.safeParse({ ...validCreate, deadline: "2026-12-12T17:00+03:00" }).success,
      true
    );
  });

  test("bütçe sınırları ve tam sayı kuralı (AC-2)", () => {
    for (const ok of [BRIEF_LIMITS.budgetMinCents, BRIEF_LIMITS.budgetMaxCents]) {
      assert.equal(BriefCreateInputSchema.safeParse({ ...validCreate, budgetCents: ok }).success, true);
    }
    for (const bad of [99, 1_000_000_001, 0, -5, 150.5, "1000", true]) {
      assert.equal(BriefCreateInputSchema.safeParse({ ...validCreate, budgetCents: bad }).success, false, String(bad));
    }
  });

  test("ofsetsiz zaman, 11 yönerge ve null alanlar reddedilir (AC-2, AC-10)", () => {
    assert.equal(BriefCreateInputSchema.safeParse({ ...validCreate, deadline: "2026-12-12T17:00:00" }).success, false);
    assert.equal(BriefCreateInputSchema.safeParse({ ...validCreate, guidelines: Array(11).fill("m") }).success, false);
    for (const key of Object.keys(validCreate)) {
      assert.equal(BriefCreateInputSchema.safeParse({ ...validCreate, [key]: null }).success, false, key);
    }
    assert.equal(BriefTransitionInputSchema.safeParse({ to: "assigned", expectedStatus: "published", assignedCreatorId: null }).success, false);
  });

  test("bilinmeyen alan ve düzenlemede publish kabul edilmez", () => {
    assert.equal(BriefCreateInputSchema.safeParse({ ...validCreate, extra: 1 }).success, false);
    assert.equal(BriefEditInputSchema.safeParse({ publish: true }).success, false);
    assert.equal(BriefEditInputSchema.safeParse({ title: "Yeni başlık" }).success, true);
  });
});

describe("Spec 0009 — brief API response schemas", () => {
  const brandView = {
    id: "0190f1a2-0000-7000-8000-000000000001",
    title: "SaaS onboarding videoları",
    description: "Yeni kullanıcıların ilk 5 dakikasını anlatan videolar.",
    category: "saas",
    budgetCents: 4_250_000,
    deadline: "2026-12-20T15:00:00Z",
    status: "assigned",
    guidelines: [],
    createdAt: "2026-11-22T13:05:00Z",
    updatedAt: "2026-11-22T13:05:00Z",
    assignedCreatorId: "creator-1",
    assignedCreatorEmail: "deniz.creator@ornek.com",
    applicantCount: 3,
  };

  test("marka ve creator görünümleri", () => {
    assert.equal(BriefResponseSchema.safeParse({ brief: brandView }).success, true);
    const creatorView = { ...brandView, status: "published", assignedCreatorId: undefined, assignedCreatorEmail: undefined, applicantCount: undefined, myApplication: { status: "active", appliedAt: "2026-11-21T11:12:00Z" } };
    assert.equal(BriefListResponseSchema.safeParse({ briefs: [creatorView] }).success, true);
  });

  test("başvuranlar ve başvurularım", () => {
    assert.equal(
      ApplicantsResponseSchema.safeParse({ applicants: [{ creatorId: "c1", email: "a@b.co", appliedAt: "2026-11-22T14:20:00Z" }] }).success,
      true
    );
    const parsed = MyApplicationsResponseSchema.safeParse({
      applications: [
        { outcome: "selected", title: "T", category: "fitness", budgetCents: 975000, deadline: "2027-01-05T09:00:00Z", appliedAt: "2026-11-20T10:00:00Z", briefVisible: true, briefId: "b1", briefStatus: "assigned" },
        { outcome: "not_selected", title: "U", category: "fashion", budgetCents: 1800000, deadline: "2026-12-12T14:00:00Z", appliedAt: "2026-11-20T10:00:00Z", briefVisible: false },
      ],
    });
    assert.equal(parsed.success, true);
  });

  test("BRIEF_CHANGED hata gövdesi güncel briefi taşır; tüm sebep kodları tanımlı", () => {
    const changed = BriefApiErrorSchema.parse({
      error: { code: "BRIEF_CHANGED", message: "Brief bu arada değişti. Güncel hali gösteriliyor.", details: [] },
      brief: { ...brandView, status: "cancelled" },
    });
    assert.equal(changed.brief?.status, "cancelled");
    for (const code of ["FIELD_TYPE", "FIELD_NULL", "BRIEF_NOT_FOUND", "NOT_AN_APPLICANT", "DELIVERABLE_INVALID_URL"]) {
      assert.equal(BriefApiReasonCodeSchema.safeParse(code).success, true, code);
    }
  });
});
