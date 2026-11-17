import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  canTransitionBriefStatus,
  transitionBrief,
  type Brief,
  type BriefStatus
} from "../src/schemas/collab.ts";

describe("Shared Collab Hardening — Brief Transition Rules (Spec 0006)", () => {
  const pastUpdatedAt = "2026-01-01T00:00:00.000Z";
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
    assignedCreatorId: undefined,
    deliverableUrl: undefined,
    guidelines: ["9:16 dikey", "Kanca ilk 3 sn"],
    createdAt: pastUpdatedAt,
    updatedAt: pastUpdatedAt
  };

  function assertTransitioned(input: Brief, result: Brief, expected: Partial<Brief>) {
    const { updatedAt, ...rest } = result;
    const { updatedAt: _inputUpdatedAt, ...inputRest } = input;
    assert.deepStrictEqual(rest, { ...inputRest, ...expected });
    assert.notEqual(updatedAt, input.updatedAt);
    assert.ok(!Number.isNaN(Date.parse(updatedAt)));
  }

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
      assertTransitioned(submittedBrief, res1, {
        status: "assigned",
        assignedCreatorId: "creator-001",
        deliverableUrl: undefined
      });

      // Creator alanı boş bırakılarak revizyon
      const res2 = transitionBrief(
        submittedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(res2.status, "assigned");
      assert.equal(res2.assignedCreatorId, "creator-001");
      assertTransitioned(submittedBrief, res2, {
        status: "assigned",
        assignedCreatorId: "creator-001",
        deliverableUrl: undefined
      });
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
      assertTransitioned(submittedBrief, revisedBrief, {
        status: "assigned",
        assignedCreatorId: "creator-001",
        deliverableUrl: undefined
      });

      // Creator yeni bir linkle tekrar teslim eder
      const revisedInput = { ...revisedBrief, updatedAt: pastUpdatedAt };
      const reSubmitted = transitionBrief(
        revisedInput,
        "submitted",
        { role: "creator", userId: "creator-001" },
        { deliverableUrl: "https://example.com/revize-teslimat.mp4" }
      );

      assert.equal(reSubmitted.status, "submitted");
      assert.equal(reSubmitted.assignedCreatorId, "creator-001");
      assert.equal(reSubmitted.deliverableUrl, "https://example.com/revize-teslimat.mp4");
      assertTransitioned(revisedInput, reSubmitted, {
        status: "submitted",
        deliverableUrl: "https://example.com/revize-teslimat.mp4"
      });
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
      assertTransitioned(baseBrief, published, { status: "published" });

      // 2. published -> assigned (brand)
      const publishedInput = { ...published, updatedAt: pastUpdatedAt };
      const assigned = transitionBrief(
        publishedInput,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "creator-001" }
      );
      assert.equal(assigned.status, "assigned");
      assert.equal(assigned.assignedCreatorId, "creator-001");
      assertTransitioned(publishedInput, assigned, {
        status: "assigned",
        assignedCreatorId: "creator-001"
      });

      // 3. assigned -> submitted (creator)
      const assignedInput = { ...assigned, updatedAt: pastUpdatedAt };
      const submitted = transitionBrief(
        assignedInput,
        "submitted",
        { role: "creator", userId: "creator-001" },
        { deliverableUrl: "https://example.com/final-video.mp4" }
      );
      assert.equal(submitted.status, "submitted");
      assert.equal(submitted.deliverableUrl, "https://example.com/final-video.mp4");
      assertTransitioned(assignedInput, submitted, {
        status: "submitted",
        deliverableUrl: "https://example.com/final-video.mp4"
      });

      // 4. submitted -> approved (brand)
      const submittedInput = { ...submitted, updatedAt: pastUpdatedAt };
      const approved = transitionBrief(
        submittedInput,
        "approved",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(approved.status, "approved");
      assertTransitioned(submittedInput, approved, { status: "approved" });

      // 5. approved -> completed (brand)
      const approvedInput = { ...approved, updatedAt: pastUpdatedAt };
      const completed = transitionBrief(
        approvedInput,
        "completed",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(completed.status, "completed");
      assertTransitioned(approvedInput, completed, { status: "completed" });
    });

    test("PB-1: Teslimat öncesi iptal mümkündür; teslimat sonrası iptal ve yetkisiz iptal/tamamlama engellenir", () => {
      // Teslimat öncesi iptal (draft -> cancelled)
      const cancelledDraft = transitionBrief(
        baseBrief,
        "cancelled",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(cancelledDraft.status, "cancelled");
      assertTransitioned(baseBrief, cancelledDraft, { status: "cancelled" });

      // Teslimat öncesi iptal (published -> cancelled)
      const published = transitionBrief(
        baseBrief,
        "published",
        { role: "brand", userId: "brand-123" }
      );
      const publishedInput = { ...published, updatedAt: pastUpdatedAt };
      const cancelledPublished = transitionBrief(
        publishedInput,
        "cancelled",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(cancelledPublished.status, "cancelled");
      assertTransitioned(publishedInput, cancelledPublished, { status: "cancelled" });

      // Teslimat öncesi iptal (assigned -> cancelled)
      const assigned = transitionBrief(
        publishedInput,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "creator-001" }
      );
      const assignedInput = { ...assigned, updatedAt: pastUpdatedAt };
      const cancelledAssigned = transitionBrief(
        assignedInput,
        "cancelled",
        { role: "brand", userId: "brand-123" }
      );
      assert.equal(cancelledAssigned.status, "cancelled");
      assertTransitioned(assignedInput, cancelledAssigned, { status: "cancelled" });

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

  describe("Review round 1 hardening (F1…F7)", () => {
    test("F1: Admin yetkisiz geçiş alanları gönderdiğinde ASSIGNEE_NOT_ALLOWED ve DELIVERABLE_NOT_ALLOWED döner", () => {
      // admin, assignedCreatorId ile -> approved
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
            { role: "admin", userId: "admin-001" },
            { assignedCreatorId: "creator-002" }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        submittedBrief
      );

      // admin, assignedCreatorId ile -> cancelled
      const publishedBrief: Brief = { ...baseBrief, status: "published" };
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "cancelled",
            { role: "admin", userId: "admin-001" },
            { assignedCreatorId: "creator-002" }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        publishedBrief
      );

      // admin, deliverableUrl ile -> approved
      assertRejection(
        () =>
          transitionBrief(
            submittedBrief,
            "approved",
            { role: "admin", userId: "admin-001" },
            { deliverableUrl: "https://example.com/v2.mp4" }
          ),
        "DELIVERABLE_NOT_ALLOWED",
        submittedBrief
      );

      // admin, deliverableUrl ile -> assigned
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "admin", userId: "admin-001" },
            { assignedCreatorId: "creator-001", deliverableUrl: "https://example.com/v.mp4" }
          ),
        "DELIVERABLE_NOT_ALLOWED",
        publishedBrief
      );
    });

    test("F1: Atanmış creator, teslimde KENDİ kimliğini assignedCreatorId olarak gönderirse ASSIGNEE_NOT_ALLOWED döner", () => {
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
              assignedCreatorId: "creator-001"
            }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        assignedBrief
      );
    });

    test("F1: Boşluklu ('', '   ') değerler verilmemiş sayılır; publish ve approve başarılı olur", () => {
      // draft -> published sırasında boşluklu alanlar görmezden gelinir ve başarılı olur
      const published = transitionBrief(
        baseBrief,
        "published",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "   ", deliverableUrl: "" }
      );
      assert.equal(published.status, "published");
      assert.equal(published.assignedCreatorId, undefined);
      assert.equal(published.deliverableUrl, undefined);
      assertTransitioned(baseBrief, published, { status: "published" });

      // submitted -> approved sırasında boşluklu alanlar görmezden gelinir ve başarılı olur
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/v.mp4"
      };
      const approved = transitionBrief(
        submittedBrief,
        "approved",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "", deliverableUrl: "   " }
      );
      assert.equal(approved.status, "approved");
      assertTransitioned(submittedBrief, approved, { status: "approved" });
    });

    test("F1: Teslimatta deliverableUrl '' veya '   ' gönderilirse DELIVERABLE_INVALID_URL döner", () => {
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
            { deliverableUrl: "" }
          ),
        "DELIVERABLE_INVALID_URL",
        assignedBrief
      );
      assertRejection(
        () =>
          transitionBrief(
            assignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "   " }
          ),
        "DELIVERABLE_INVALID_URL",
        assignedBrief
      );
    });

    test("F1: Revizyonda assignedCreatorId '' veya '   ' ise creator korunur", () => {
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/v.mp4"
      };
      const res1 = transitionBrief(
        submittedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "   " }
      );
      assert.equal(res1.status, "assigned");
      assert.equal(res1.assignedCreatorId, "creator-001");
      assert.equal(res1.deliverableUrl, undefined);
      assertTransitioned(submittedBrief, res1, {
        status: "assigned",
        assignedCreatorId: "creator-001",
        deliverableUrl: undefined
      });

      const res2 = transitionBrief(
        submittedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "" }
      );
      assert.equal(res2.status, "assigned");
      assert.equal(res2.assignedCreatorId, "creator-001");
      assert.equal(res2.deliverableUrl, undefined);
      assertTransitioned(submittedBrief, res2, {
        status: "assigned",
        assignedCreatorId: "creator-001",
        deliverableUrl: undefined
      });
    });

    test("F2: assigned'a geçişte creator verilmezse (yok / '' / '   ') ASSIGNEE_REQUIRED döner", () => {
      const publishedBrief: Brief = { ...baseBrief, status: "published" };

      // payload yok
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" }
          ),
        "ASSIGNEE_REQUIRED",
        publishedBrief
      );

      // payload assignedCreatorId: ""
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: "" }
          ),
        "ASSIGNEE_REQUIRED",
        publishedBrief
      );

      // payload assignedCreatorId: "   "
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: "   " }
          ),
        "ASSIGNEE_REQUIRED",
        publishedBrief
      );
    });

    test("F4: submitted durumundaki briefe YENİ linkle submitted isteği SAME_STATUS döner", () => {
      const submittedBrief: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: "creator-001",
        deliverableUrl: "https://example.com/old.mp4"
      };
      assertRejection(
        () =>
          transitionBrief(
            submittedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "https://example.com/new.mp4" }
          ),
        "SAME_STATUS",
        submittedBrief
      );
    });

    test("F5: URL kullanıcı adı/şifre içeriyorsa DELIVERABLE_INVALID_URL döner", () => {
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
            { deliverableUrl: "https://user:pass@host.com/v" }
          ),
        "DELIVERABLE_INVALID_URL",
        assignedBrief
      );
    });

    test("F5: URL normalize edilerek saklanır (href; lowercase host ve newline temizliği)", () => {
      const assignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001"
      };

      // HTTPS uppercase scheme/host -> lowercase normalize href
      const res1 = transitionBrief(
        assignedBrief,
        "submitted",
        { role: "creator", userId: "creator-001" },
        { deliverableUrl: "HTTPS://X.com/a" }
      );
      assert.equal(res1.deliverableUrl, "https://x.com/a");
      assertTransitioned(assignedBrief, res1, {
        status: "submitted",
        deliverableUrl: "https://x.com/a"
      });

      // newline içeren URL new URL tarafından temizleniyorsa saklanan linkte newline olmamalıdır
      const res2 = transitionBrief(
        assignedBrief,
        "submitted",
        { role: "creator", userId: "creator-001" },
        { deliverableUrl: "https://x.com/\nfoo" }
      );
      assert.equal(res2.deliverableUrl?.includes("\n"), false);
      assert.equal(res2.deliverableUrl, "https://x.com/foo");
      assertTransitioned(assignedBrief, res2, {
        status: "submitted",
        deliverableUrl: "https://x.com/foo"
      });
    });

    test("F6: string olmayan payload değerleri (123 vb.) TypeError değil BriefTransitionError fırlatır", () => {
      const publishedBrief: Brief = { ...baseBrief, status: "published" };
      const assignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001"
      };

      // assigned'a geçişte non-string creator -> ASSIGNEE_REQUIRED
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: 123 as any }
          ),
        "ASSIGNEE_REQUIRED",
        publishedBrief
      );

      // draft -> published sırasında non-string creator -> ASSIGNEE_NOT_ALLOWED
      const draftBrief: Brief = { ...baseBrief, status: "draft" };
      assertRejection(
        () =>
          transitionBrief(
            draftBrief,
            "published",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: 123 as any }
          ),
        "ASSIGNEE_NOT_ALLOWED",
        draftBrief
      );

      // submitted'a geçişte non-string deliverableUrl -> DELIVERABLE_INVALID_URL
      assertRejection(
        () =>
          transitionBrief(
            assignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: 123 as any }
          ),
        "DELIVERABLE_INVALID_URL",
        assignedBrief
      );

      // assigned'a geçişte non-string deliverableUrl -> DELIVERABLE_NOT_ALLOWED
      assertRejection(
        () =>
          transitionBrief(
            publishedBrief,
            "assigned",
            { role: "brand", userId: "brand-123" },
            { assignedCreatorId: "creator-001", deliverableUrl: 123 as any }
          ),
        "DELIVERABLE_NOT_ALLOWED",
        publishedBrief
      );
    });

    test("F7: brief.assignedCreatorId sadece boşluk ('   ') olan briefe teslimat isteği NO_ASSIGNEE ile reddedilir", () => {
      const whitespaceAssignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "   "
      };

      // creator denemesi
      assertRejection(
        () =>
          transitionBrief(
            whitespaceAssignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "https://example.com/v.mp4" }
          ),
        "NO_ASSIGNEE",
        whitespaceAssignedBrief
      );

      // admin denemesi
      assertRejection(
        () =>
          transitionBrief(
            whitespaceAssignedBrief,
            "submitted",
            { role: "admin", userId: "admin-001" },
            { deliverableUrl: "https://example.com/v.mp4" }
          ),
        "NO_ASSIGNEE",
        whitespaceAssignedBrief
      );
    });
  });

  describe("Review round 2 hardening (F1…F3)", () => {
    test("F1a: Admin, başka bir markanın published briefini 'assigned' durumuna geçirip creator atayabilir", () => {
      const publishedBrief: Brief = {
        ...baseBrief,
        brandId: "brand-other",
        status: "published"
      };

      const res = transitionBrief(
        publishedBrief,
        "assigned",
        { role: "admin", userId: "admin-1" },
        { assignedCreatorId: "creator-001" }
      );

      assert.equal(res.status, "assigned");
      assert.equal(res.assignedCreatorId, "creator-001");
      assertTransitioned(publishedBrief, res, {
        status: "assigned",
        assignedCreatorId: "creator-001"
      });
    });

    test("F1b: Admin, başka creator'a atanmış brief için teslimat yapabilir ve link normalize edilir", () => {
      const assignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001"
      };

      const res = transitionBrief(
        assignedBrief,
        "submitted",
        { role: "admin", userId: "admin-1" },
        { deliverableUrl: "HTTPS://Example.com/v.mp4" }
      );

      assert.equal(res.status, "submitted");
      assert.equal(res.deliverableUrl, "https://example.com/v.mp4");
      assertTransitioned(assignedBrief, res, {
        status: "submitted",
        deliverableUrl: "https://example.com/v.mp4"
      });
    });

    test("F2: userinfo tek taraflı varyantları ('https://user@host.com/v' ve 'https://:pass@host.com/v') DELIVERABLE_INVALID_URL ile reddedilir", () => {
      const assignedBrief: Brief = {
        ...baseBrief,
        status: "assigned",
        assignedCreatorId: "creator-001"
      };

      // Yalnızca kullanıcı adı içeren URL
      assertRejection(
        () =>
          transitionBrief(
            assignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "https://user@host.com/v" }
          ),
        "DELIVERABLE_INVALID_URL",
        assignedBrief
      );

      // Yalnızca şifre içeren URL
      assertRejection(
        () =>
          transitionBrief(
            assignedBrief,
            "submitted",
            { role: "creator", userId: "creator-001" },
            { deliverableUrl: "https://:pass@host.com/v" }
          ),
        "DELIVERABLE_INVALID_URL",
        assignedBrief
      );
    });

    test("F3: Atama dışı geçişlerde (örn. submitted -> approved) assignedCreatorId trim edilerek normalize edilmiş saklanır", () => {
      const submittedWithSpaces: Brief = {
        ...baseBrief,
        status: "submitted",
        assignedCreatorId: " creator-001 ",
        deliverableUrl: "https://example.com/v.mp4"
      };

      const approved = transitionBrief(
        submittedWithSpaces,
        "approved",
        { role: "brand", userId: "brand-123" }
      );

      assert.equal(approved.status, "approved");
      assert.equal(approved.assignedCreatorId, "creator-001");
      assertTransitioned(submittedWithSpaces, approved, {
        status: "approved",
        assignedCreatorId: "creator-001"
      });
    });
  });

  describe("Review round 3 hardening (F1…F2)", () => {
    test("F2b: Published brief'te önceden creator varken marka yeni creator atayabilir", () => {
      const publishedBrief: Brief = {
        ...baseBrief,
        status: "published",
        assignedCreatorId: "creator-old"
      };

      const res = transitionBrief(
        publishedBrief,
        "assigned",
        { role: "brand", userId: "brand-123" },
        { assignedCreatorId: "creator-new" }
      );

      assert.equal(res.status, "assigned");
      assert.equal(res.assignedCreatorId, "creator-new");
      assertTransitioned(publishedBrief, res, {
        status: "assigned",
        assignedCreatorId: "creator-new"
      });
    });
  });
});
