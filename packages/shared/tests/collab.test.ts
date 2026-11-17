import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  BriefSchema,
  BriefStatusSchema,
  canTransitionBriefStatus,
  transitionBrief,
  validateCreateBriefInput,
  type Brief
} from "../src/schemas/collab.ts";

describe("Shared Collab — Schemas, Validation & State Machine", () => {
  const futureDate = new Date(Date.now() + 86400000 * 7).toISOString(); // 7 gün sonra
  const pastDate = new Date(Date.now() - 86400000).toISOString(); // 1 gün önce

  const validBrief: Brief = {
    id: "brief-101",
    campaignId: "camp-001",
    brandId: "brand-123",
    title: "Yaz Kampanyası Reels Serisi",
    description: "Markamızın yeni spor giyim koleksiyonu için dinamik 3 adet dikey video kurgusu.",
    category: "fitness",
    budgetCents: 1500000, // 15.000 TL
    deadline: futureDate,
    status: "draft",
    guidelines: ["9:16 format", "İlk 3 saniye kanca", "Marka logosu sonda"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  };

  test("AC-1: BriefStatusSchema and BriefSchema validate valid data", () => {
    assert.equal(BriefStatusSchema.parse("published"), "published");
    assert.throws(() => BriefStatusSchema.parse("invalid_status"));

    const parsed = BriefSchema.parse(validBrief);
    assert.equal(parsed.title, "Yaz Kampanyası Reels Serisi");
    assert.equal(parsed.budgetCents, 1500000);
    assert.equal(parsed.status, "draft");
  });

  test("AC-2: Input validation rejects negative budget, past deadline and short titles", () => {
    // Negatif bütçe reddi
    const negativeBudget = { ...validBrief, budgetCents: -500 };
    assert.throws(() => BriefSchema.parse(negativeBudget));

    // Sıfır bütçe reddi
    const zeroBudget = { ...validBrief, budgetCents: 0 };
    assert.throws(() => BriefSchema.parse(zeroBudget));

    // Kısa başlık reddi
    const shortTitle = { ...validBrief, title: "ab" };
    assert.throws(() => BriefSchema.parse(shortTitle));

    // Geçmiş tarih reddi
    const pastDeadlineBrief = { ...validBrief, deadline: pastDate };
    const validation = validateCreateBriefInput(pastDeadlineBrief);
    assert.equal(validation.valid, false);
    assert.match(validation.errors?.[0] || "", /gelecekte/);

    // Geçerli brief kabulü
    const validValidation = validateCreateBriefInput(validBrief);
    assert.equal(validValidation.valid, true);
  });

  test("AC-3: State machine enforces allowed transitions and blocks invalid leaps", () => {
    // Geçerli geçişler
    assert.equal(canTransitionBriefStatus("draft", "published"), true);
    assert.equal(canTransitionBriefStatus("published", "assigned"), true);
    assert.equal(canTransitionBriefStatus("assigned", "submitted"), true);
    assert.equal(canTransitionBriefStatus("submitted", "approved"), true);
    assert.equal(canTransitionBriefStatus("approved", "completed"), true);

    // Geçersiz geçişler (Kuralsız durum atlamaları)
    assert.equal(canTransitionBriefStatus("draft", "approved"), false);
    assert.equal(canTransitionBriefStatus("draft", "completed"), false);
    assert.equal(canTransitionBriefStatus("published", "completed"), false);
    assert.equal(canTransitionBriefStatus("completed", "draft"), false);
    assert.equal(canTransitionBriefStatus("cancelled", "published"), false);

    // Teslimat sonrası iptal yasağı (Finding 2)
    assert.equal(canTransitionBriefStatus("submitted", "cancelled"), false);
  });

  test("AC-4: Role authorization blocks unauthorized operations (OWASP)", () => {
    // Creator, brief'i yayınlayamaz veya onaylayamaz
    assert.throws(
      () =>
        transitionBrief(validBrief, "published", {
          role: "creator",
          userId: "creator-001"
        }),
      /brand/
    );

    // Brand yayınlayabilir
    const published = transitionBrief(validBrief, "published", {
      role: "brand",
      userId: "brand-123"
    });
    assert.equal(published.status, "published");

    // Atama için assignedCreatorId zorunludur (Finding 4)
    assert.throws(
      () =>
        transitionBrief(published, "assigned", {
          role: "brand",
          userId: "brand-123"
        }),
      /assignedCreatorId/
    );

    // Brand, brief'i creator'a atayabilir
    const assigned = transitionBrief(
      published,
      "assigned",
      { role: "brand", userId: "brand-123" },
      { assignedCreatorId: "creator-001" }
    );
    assert.equal(assigned.status, "assigned");
    assert.equal(assigned.assignedCreatorId, "creator-001");

    // Brand teslimat yapamaz, sadece Creator yapabilir
    assert.throws(
      () =>
        transitionBrief(assigned, "submitted", {
          role: "brand",
          userId: "brand-123"
        }),
      /creator/
    );

    // Creator teslimat URL'si olmadan teslim edemez
    assert.throws(
      () =>
        transitionBrief(assigned, "submitted", {
          role: "creator",
          userId: "creator-001"
        }),
      /teslimat URL/
    );

    // Creator geçerli teslimat yapar
    const submitted = transitionBrief(
      assigned,
      "submitted",
      { role: "creator", userId: "creator-001" },
      { deliverableUrl: "https://storage.bdmmedia.com/videos/v101.mp4" }
    );
    assert.equal(submitted.status, "submitted");
    assert.equal(submitted.deliverableUrl, "https://storage.bdmmedia.com/videos/v101.mp4");

    // Creator kendi teslimatını onaylayamaz, yalnızca Brand onaylayabilir
    assert.throws(
      () =>
        transitionBrief(submitted, "approved", {
          role: "creator",
          userId: "creator-001"
        }),
      /brand/
    );

    // Brand onaylar
    const approved = transitionBrief(submitted, "approved", {
      role: "brand",
      userId: "brand-123"
    });
    assert.equal(approved.status, "approved");
  });

  test("AC-4 (IDOR Koruması & Sınır Güvenliği - OWASP API1:2023)", () => {
    const published = transitionBrief(validBrief, "published", {
      role: "brand",
      userId: "brand-123"
    });

    // Başka bir marka (brand-999) briefi iptal edemez veya atayamaz (IDOR)
    assert.throws(
      () =>
        transitionBrief(published, "cancelled", {
          role: "brand",
          userId: "brand-999"
        }),
      /IDOR/
    );

    // İptal yetkisi yalnızca brief sahibi markaya aittir (Finding 3)
    assert.throws(
      () =>
        transitionBrief(published, "cancelled", {
          role: "creator",
          userId: "creator-001"
        }),
      /brand/
    );

    // Atanan üretici dışında başka bir üretici teslimat yapamaz (IDOR)
    const assigned = transitionBrief(
      published,
      "assigned",
      { role: "brand", userId: "brand-123" },
      { assignedCreatorId: "creator-001" }
    );

    assert.throws(
      () =>
        transitionBrief(
          assigned,
          "submitted",
          { role: "creator", userId: "creator-hacker" },
          { deliverableUrl: "https://bad.com/hack.mp4" }
        ),
      /IDOR/
    );

    // Teslimat yapıldıktan sonra iptal edilemez (Finding 2)
    const submitted = transitionBrief(
      assigned,
      "submitted",
      { role: "creator", userId: "creator-001" },
      { deliverableUrl: "https://storage.bdmmedia.com/videos/valid.mp4" }
    );

    assert.throws(
      () =>
        transitionBrief(submitted, "cancelled", {
          role: "brand",
          userId: "brand-123"
        }),
      /Geçersiz durum geçişi/
    );
  });
});
