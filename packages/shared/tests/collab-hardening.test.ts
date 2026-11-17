import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  canTransitionBriefStatus,
  transitionBrief,
  type Brief,
  type BriefStatus
} from "../src/schemas/collab.ts";

describe("Shared Collab Hardening — Brief Transition Rules (Spec 0006)", () => {
  const baseBrief: Brief = {
    id: "brief-001",
    campaignId: "camp-001",
    brandId: "brand-123",
    title: "Viral Reels Lansman Kampanyası",
    description: "Yeni ürün lansmanı için 3 adet dinamik dikey video.",
    category: "tech",
    budgetCents: 2000000,
    deadline: new Date(Date.now() + 86400000 * 7).toISOString(),
    status: "draft",
    guidelines: ["9:16 dikey", "Kanca ilk 3 sn"],
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  };

  function assertRejection(
    fn: () => unknown,
    expectedCode: string,
    inputBrief: Brief
  ) {
    const clone = structuredClone(inputBrief);
    assert.throws(
      () => fn(),
      (err: any) => {
        assert.equal(err?.code, expectedCode, `Beklenen hata kodu '${expectedCode}', alınan: '${err?.code}' (${err?.message})`);
        return true;
      }
    );
    assert.deepStrictEqual(inputBrief, clone, "Giriş briefi derin eşit kalmalıdır (değişmemelidir)");
  }

  describe("CB-1: Aynı duruma geçiş yasağı", () => {
    const statuses: BriefStatus[] = [
      "draft",
      "published",
      "assigned",
      "submitted",
      "approved",
      "completed",
      "cancelled"
    ];

    test("CB-1: canTransitionBriefStatus aynı durum için false döner", () => {
      for (const s of statuses) {
        assert.equal(
          canTransitionBriefStatus(s, s),
          false,
          `canTransitionBriefStatus('${s}', '${s}') false dönmelidir`
        );
      }
    });

    test("CB-1: transitionBrief aynı duruma geçişi SAME_STATUS ile reddeder ve brief değişmez", () => {
      const roles = [
        { role: "brand" as const, userId: "brand-123" },
        { role: "creator" as const, userId: "creator-001" },
        { role: "admin" as const, userId: "admin-999" }
      ];

      for (const s of statuses) {
        const brief: Brief = {
          ...baseBrief,
          status: s,
          assignedCreatorId: s === "assigned" || s === "submitted" ? "creator-001" : undefined,
          deliverableUrl: s === "submitted" ? "https://example.com/video.mp4" : undefined
        };

        for (const actor of roles) {
          assertRejection(
            () => transitionBrief(brief, s, actor),
            "SAME_STATUS",
            brief
          );
        }
      }
    });
  });

  describe("CB-2: Atama bilgisi yetki ve geçiş kuralları", () => {
    test("CB-2: Atama bilgisi yalnızca 'assigned' geçişinde kabul edilir, diğer geçişlerde ASSIGNEE_NOT_ALLOWED döner", () => {
      // draft -> published sırasında atama gönderilemez
      const draftBrief: Brief = { ...baseBrief, status: "draft" };
      assertRejection(
        () =>
          transitionBrief(
            draftBrief,
            "published",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: "creator-002" }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        draftBrief
      );

      // submitted -> approved sırasında atama gönderilemez
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/v.mp4"
      };
      assertRejection(
        () =>
          transitionBrief(
            submittedBrief,
            "approved",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: "creator-002" }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        submittedBrief
      );

      // Creator teslimat sırasında (assigned -> submitted) başkasını atayamaz
      const assignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001"
      };
      assertRejection(
        () =>
          transitionBrief(
            assignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            {
              deliverableUrl: "https://example.com/v.mp4",
              assignedCreatorId: "creator-002"
            }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        assignedBrief
      );
    });

    test("CB-2: Revizyonda (submitted -> assigned) farklı bir creator atanması ASSIGNEE_CHANGE_ON_REVISION ile reddedilir", () => {
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/v.mp4"
      };

      assertRejection(
        () =>
          transitionBrief(
            submittedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: "creator-999" }
          ),
        "ASSIGNEE_CHANGE_ON_REVISION",
        submittedBrief
      );
    });

    test("CB-2: Revizyonda aynı creator kimliği gönderilirse veya hiç gönderilmezse kabul edilir (R-5)", () => {
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/v.mp4"
      };

      // Aynı creator gönderilerek revizyon
      const res1 = transitionBrief(
        submittedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "creator-001" }
      );
      assert.equal(res1.status, "assigned");
      assert.equal(res1.assignedCreatorId, "creator-001");

      // Creator alanı boş bırakılarak revizyon
      const res2 = transitionBrief(
        submittedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(res2.status, "assigned");
      assert.equal(res2.assignedCreatorId, "creator-001");
    });
  });

  describe("CB-3: Teslimat linki doğrulama ve kilit kuralları", () => {
    test("CB-3: Teslimat linki yalnızca 'submitted' durumuna geçişte verilebilir, diğer geçişlerde DELIVERABLE_NOT_ALLOWED döner", () => {
      const publishedBrief: Brief = { ...baseBrief, status: "published" };
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" },
            {
              assignedCreatorId: "creator-001",
              deliverableUrl: "https://example.com/v.mp4"
            }
          ),
        "DELIVERABLE_NOT_ALLOWED",
        publishedBrief
      );

      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/v.mp4"
      };
      assertRejection(
        () =>
          transitionBrief(
            submittedBrief,
            "approved",
            { role: "brand", userId: "brand-123" },
            { deliverableUrl: "https://example.com/new.mp4" }
          ),
        "DELIVERABLE_NOT_ALLOWED",
        submittedBrief
      );
    });

    test("CB-3: Zaten teslimat linki olan brief kilitlidir, temizlenmeden tekrar teslim edilemez (DELIVERABLE_LOCKED)", () => {
      const lockedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/old-video.mp4"
      };

      assertRejection(
        () =>
          transitionBrief(
            lockedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "https://example.com/new-video.mp4" }
          ),
        "DELIVERABLE_LOCKED",
        lockedBrief
      );
    });

    test("CB-3: Teslimat linki geçerli bir http/https adresi olmalıdır; ftp, javascript veya geçersiz adresler DELIVERABLE_INVALID_URL ile reddedilir", () => {
      const assignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001"
      };

      const invalidUrls = [
        "ftp://storage.bdmmedia.com/video.mp4",
        "javascript:alert(1)",
        "not-a-valid-url",
        "//storage.bdmmedia.com/video.mp4",
        "mailto:creator@bdmmedia.com"
      ];

      for (const url of invalidUrls) {
        assertRejection(
          () =>
            transitionBrief(
              assignedBrief,
              "submitted",
              { role: "creator", userId: "creator-001" },
              { deliverableUrl: url }
            ),
          "DELIVERABLE_INVALID_URL",
          assignedBrief
        );
      }
    });
  });

  describe("CB-4: Atanmış creator'ı olmayan briefe teslimat yasağı", () => {
    test("CB-4: Atanmış creator'ı olmayan briefe teslimat isteği (creator veya admin) NO_ASSIGNEE ile reddedilir", () => {
      const unassignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: undefined
      };

      // Creator tarafından deneme
      assertRejection(
        () =>
          transitionBrief(
            unassignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "https://example.com/v.mp4" }
          ),
        "NO_ASSIGNEE",
        unassignedBrief
      );

      // Admin tarafından deneme
      assertRejection(
        () =>
          transitionBrief(
            unassignedBrief,
            "submitted",
            { role: "admin", userId: "admin-001" },
            { deliverableUrl: "https://example.com/v.mp4" }
          ),
        "NO_ASSIGNEE",
        unassignedBrief
      );
    });
  });

  describe("CB-5: Revizyon döngüsü ve teslimat linkinin sıfırlanması", () => {
    test("CB-5: Sahibi marka submitted briefi assigned durumuna geri aldığında deliverableUrl temizlenir ve yeniden teslim edilebilir", () => {
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/ilk-teslimat.mp4"
      };

      // Marka revizyona gönderir (submitted -> assigned)
      const revisedBrief = transitionBrief(
        submittedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" }
      );

      assert.equal(revisedBrief.status, "assigned");
      assert.equal(revisedBrief.assignedCreatorId, "creator-001");
      assert.equal(revisedBrief.deliverableUrl, undefined, "Revizyonda önceki teslimat linki temizlenmelidir");

      // Creator yeni bir linkle tekrar teslim eder
      const reSubmitted = transitionBrief(
        revisedBrief,
        "submitted",
        { role: "creator", userId: "creator-001" },
        { deliverableUrl: "https://example.com/revize-teslimat.mp4" }
      );

      assert.equal(reSubmitted.status, "submitted");
      assert.equal(reSubmitted.assignedCreatorId, "creator-001");
      assert.equal(reSubmitted.deliverableUrl, "https://example.com/revize-teslimat.mp4");
    });
  });

  describe("PB-1: Korunan tam yaşam döngüsü ve iptal yetkileri", () => {
    test("PB-1: Sahibi marka ve atanmış creator ile tam yaşam döngüsü eksiksiz çalışır", () => {
      // 1. draft -> published (brand)
      const published = transitionBrief(
        baseBrief,
        "published",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(published.status, "published");

      // 2. published -> assigned (brand)
      const assigned = transitionBrief(
        published,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "creator-001" }
      );
      assert.equal(assigned.status, "assigned");
      assert.equal(assigned.assignedCreatorId, "creator-001");

      // 3. assigned -> submitted (creator)
      const submitted = transitionBrief(
        assigned,
        "submitted",
        { role: "creator", userId: "creator-001" },
        { deliverableUrl: "https://example.com/final-video.mp4" }
      );
      assert.equal(submitted.status, "submitted");
      assert.equal(submitted.deliverableUrl, "https://example.com/final-video.mp4");

      // 4. submitted -> approved (brand)
      const approved = transitionBrief(
        submitted,
        "approved",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(approved.status, "approved");

      // 5. approved -> completed (brand)
      const completed = transitionBrief(
        approved,
        "completed",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(completed.status, "completed");
    });

    test("PB-1: Teslimat öncesi iptal mümkündür; teslimat sonrası iptal ve yetkisiz iptal/tamamlama engellenir", () => {
      // Teslimat öncesi iptal (draft -> cancelled)
      const cancelledDraft = transitionBrief(
        baseBrief,
        "cancelled",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(cancelledDraft.status, "cancelled");

      // Teslimat öncesi iptal (published -> cancelled)
      const published = transitionBrief(
        baseBrief,
        "published",
        { role: "brand", userId: "brand-123" }
      );
      const cancelledPublished = transitionBrief(
        published,
        "cancelled",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(cancelledPublished.status, "cancelled");

      // Teslimat öncesi iptal (assigned -> cancelled)
      const assigned = transitionBrief(
        published,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "creator-001" }
      );
      const cancelledAssigned = transitionBrief(
        assigned,
        "cancelled",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(cancelledAssigned.status, "cancelled");

      // Teslimat sonrası iptal reddedilir (submitted -> cancelled)
      const submitted: Brief = {
        ...assigned,
        status: "submitted",
        deliverableUrl: "https://example.com/v.mp4"
      };
      assert.throws(
        () =>
          transitionBrief(submitted, "cancelled", {
            role: "brand",
            userId: "brand-123"
          }),
        /Geçersiz durum geçişi/
      );

      // İptal ve tamamlamayı creator yapamaz (yetkisiz)
      assert.throws(
        () =>
          transitionBrief(baseBrief, "cancelled", {
            role: "creator",
            userId: "creator-001"
          }),
        /brand/
      );

      const approved: Brief = {
        ...submitted,
        status: "approved"
      };
      assert.throws(
        () =>
          transitionBrief(approved, "completed", {
            role: "creator",
            userId: "creator-001"
          }),
        /brand/
      );
    });
  });
});
