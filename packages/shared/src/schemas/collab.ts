import { z } from "zod";
import { type UserRole } from "./health.ts";

export const BriefStatusSchema = z.enum([
  "draft",
  "published",
  "assigned",
  "submitted",
  "approved",
  "completed",
  "cancelled"
]);
export type BriefStatus = z.infer<typeof BriefStatusSchema>;

export const BriefCategorySchema = z.enum([
  "fashion",
  "tech",
  "fitness",
  "saas",
  "beauty",
  "food",
  "lifestyle",
  "other"
]);
export type BriefCategory = z.infer<typeof BriefCategorySchema>;

export const BriefSchema = z.object({
  id: z.string().min(1),
  campaignId: z.string().min(1),
  brandId: z.string().min(1),
  title: z.string().trim().min(3, "Başlık en az 3 karakter olmalıdır"),
  description: z.string().trim().min(10, "Açıklama en az 10 karakter olmalıdır"),
  category: BriefCategorySchema,
  budgetCents: z.number().int().positive("Bütçe pozitif tam sayı kuruş cinsinden olmalıdır"),
  deadline: z.string().datetime(),
  status: BriefStatusSchema.default("draft"),
  assignedCreatorId: z.string().optional(),
  deliverableUrl: z.string().url().optional(),
  guidelines: z.array(z.string()).default([]),
  createdAt: z.string().datetime(),
  updatedAt: z.string().datetime()
});
export type Brief = z.infer<typeof BriefSchema>;

export const CampaignSchema = z.object({
  id: z.string().min(1),
  brandId: z.string().min(1),
  title: z.string().trim().min(3),
  description: z.string().trim().min(10),
  totalBudgetCents: z.number().int().positive(),
  status: z.enum(["draft", "active", "completed", "archived"]).default("draft"),
  createdAt: z.string().datetime(),
  updatedAt: z.string().datetime()
});
export type Campaign = z.infer<typeof CampaignSchema>;

/**
 * Durum Makinesi Geçiş Matrisi (State Machine Matrix)
 */
const ALLOWED_TRANSITIONS: Record<BriefStatus, BriefStatus[]> = {
  draft: ["published", "cancelled"],
  published: ["assigned", "cancelled"],
  assigned: ["submitted", "cancelled"],
  submitted: ["approved", "assigned"],
  approved: ["completed"],
  completed: [],
  cancelled: []
};

/**
 * 0006/CB-1 & R-3: canTransitionBriefStatus(x, x) -> false döner.
 */
export function canTransitionBriefStatus(from: BriefStatus, to: BriefStatus): boolean {
  if (from === to) return false;
  const allowed = ALLOWED_TRANSITIONS[from];
  return allowed ? allowed.includes(to) : false;
}

/**
 * 0006/R-2 & F2: Ayırt Edilebilir Brief Geçiş Ret Kodları ve Hata Sınıfı
 */
export const BriefTransitionErrorCodeSchema = z.enum([
  "SAME_STATUS",
  "INVALID_TRANSITION",
  "ASSIGNEE_REQUIRED",
  "ASSIGNEE_NOT_ALLOWED",
  "ASSIGNEE_CHANGE_ON_REVISION",
  "DELIVERABLE_NOT_ALLOWED",
  "DELIVERABLE_LOCKED",
  "DELIVERABLE_INVALID_URL",
  "NO_ASSIGNEE",
  "UNAUTHORIZED_ROLE",
  "IDOR_VIOLATION"
]);
export type BriefTransitionErrorCode = z.infer<typeof BriefTransitionErrorCodeSchema>;

export class BriefTransitionError extends Error {
  readonly code: BriefTransitionErrorCode;

  constructor(code: BriefTransitionErrorCode, message: string) {
    super(message);
    this.name = "BriefTransitionError";
    this.code = code;
    Object.setPrototypeOf(this, BriefTransitionError.prototype);
  }
}

/**
 * İş Kuralları ve Rol Yetkilendirme Motoru (OWASP IDOR & Authz Korumalı — Spec 0006 Hardened)
 * Kontrol Sırası (R-4):
 * (1) Aynı durum (SAME_STATUS)
 * (2) Geçiş matrisi (INVALID_TRANSITION)
 * (3) Rol ve sahiplik (IDOR)
 * (4) Geçişe özgü alan kuralları (ASSIGNEE_NOT_ALLOWED, ASSIGNEE_REQUIRED, DELIVERABLE_NOT_ALLOWED, DELIVERABLE_LOCKED)
 * (5) Değer doğrulaması (NO_ASSIGNEE, DELIVERABLE_INVALID_URL)
 * (6) Revizyon kuralı (ASSIGNEE_CHANGE_ON_REVISION)
 */
export function transitionBrief(
  brief: Brief,
  nextStatus: BriefStatus,
  actor: { role: UserRole; userId: string },
  payload?: { deliverableUrl?: string; assignedCreatorId?: string }
): Brief {
  // 1. Aynı durum kontrolü (CB-1)
  if (brief.status === nextStatus) {
    throw new BriefTransitionError(
      "SAME_STATUS",
      `Aynı duruma geçiş yapılamaz: brief zaten '${nextStatus}' durumundadır`
    );
  }

  // 2. Durum geçiş matrisi kontrolü
  if (!canTransitionBriefStatus(brief.status, nextStatus)) {
    throw new BriefTransitionError(
      "INVALID_TRANSITION",
      `Geçersiz durum geçişi: '${brief.status}' -> '${nextStatus}'`
    );
  }

  const isAdmin = actor.role === "admin";

  // F7: Brief üzerindeki creator kimliği de trim kontrolünden geçer (boşluklu ise atanmamış sayılır)
  const rawBriefCreator = typeof brief.assignedCreatorId === "string" ? brief.assignedCreatorId.trim() : undefined;
  const effectiveBriefCreator = rawBriefCreator && rawBriefCreator.length > 0 ? rawBriefCreator : undefined;

  // 3. Rol ve sahiplik (IDOR) kontrolleri (R-1: "brand", "creator", "IDOR" alt dizeleri korunur)
  if (
    nextStatus === "published" ||
    nextStatus === "assigned" ||
    nextStatus === "approved" ||
    nextStatus === "completed" ||
    nextStatus === "cancelled"
  ) {
    if (actor.role !== "brand" && !isAdmin) {
      throw new BriefTransitionError(
        "UNAUTHORIZED_ROLE",
        `Yetkisiz işlem: '${nextStatus}' durumu için 'brand' rolü zorunludur`
      );
    }
    if (!isAdmin && actor.userId !== brief.brandId) {
      throw new BriefTransitionError(
        "IDOR_VIOLATION",
        "Yetkisiz işlem: Bu brief başka bir markaya aittir (IDOR koruması)"
      );
    }
  }

  if (nextStatus === "submitted") {
    if (actor.role !== "creator" && !isAdmin) {
      throw new BriefTransitionError(
        "UNAUTHORIZED_ROLE",
        "Yetkisiz işlem: İçerik teslimatı yalnızca 'creator' tarafından yapılabilir"
      );
    }
    if (!isAdmin && effectiveBriefCreator && actor.userId !== effectiveBriefCreator) {
      throw new BriefTransitionError(
        "IDOR_VIOLATION",
        "Yetkisiz işlem: Bu briefe yalnızca atanan içerik üreticisi teslimat yapabilir (IDOR koruması)"
      );
    }
  }

  // F6: Payload tip kontrolleri (typeof !== 'string' durumları TypeError fırlatmadan ele alınır)
  let targetCreatorId: string | undefined;
  if (payload?.assignedCreatorId !== undefined) {
    if (typeof payload.assignedCreatorId !== "string") {
      if (nextStatus === "assigned") {
        throw new BriefTransitionError(
          "ASSIGNEE_REQUIRED",
          "Atama işlemi için geçerli bir assignedCreatorId zorunludur"
        );
      } else {
        throw new BriefTransitionError(
          "ASSIGNEE_NOT_ALLOWED",
          "Atama bilgisi (assignedCreatorId) yalnızca 'assigned' durumuna geçişte belirlenebilir"
        );
      }
    }
    const trimmed = payload.assignedCreatorId.trim();
    targetCreatorId = trimmed.length > 0 ? trimmed : undefined;
  }

  let targetDeliverable: string | undefined;
  if (payload?.deliverableUrl !== undefined) {
    if (typeof payload.deliverableUrl !== "string") {
      if (nextStatus === "submitted") {
        throw new BriefTransitionError(
          "DELIVERABLE_INVALID_URL",
          "İçerik teslimatı için geçerli bir teslimat URL'si zorunludur"
        );
      } else {
        throw new BriefTransitionError(
          "DELIVERABLE_NOT_ALLOWED",
          "Teslimat linki (deliverableUrl) yalnızca 'submitted' durumuna geçişte verilebilir"
        );
      }
    }
    const trimmed = payload.deliverableUrl.trim();
    targetDeliverable = trimmed.length > 0 ? trimmed : undefined;
  }

  // 4. Geçişe özgü alan kuralları (CB-2, CB-3, F1, F2, F4)
  // Atama bilgisi yalnızca 'assigned' durumuna geçişte kabul edilir (admin dahil herkes için geçerli)
  if (nextStatus !== "assigned" && targetCreatorId !== undefined) {
    throw new BriefTransitionError(
      "ASSIGNEE_NOT_ALLOWED",
      "Atama bilgisi (assignedCreatorId) yalnızca 'assigned' durumuna geçişte belirlenebilir"
    );
  }

  // F2: 'assigned' durumuna geçerken atanan bir creator zorunludur (yeni atama veya mevcut atama)
  if (nextStatus === "assigned") {
    const effectiveCreator = targetCreatorId ?? effectiveBriefCreator;
    if (!effectiveCreator) {
      throw new BriefTransitionError(
        "ASSIGNEE_REQUIRED",
        "Atama işlemi için geçerli bir assignedCreatorId zorunludur"
      );
    }
  }

  // Teslimat linki yalnızca 'submitted' durumuna geçişte verilebilir (admin dahil herkes için geçerli)
  if (nextStatus !== "submitted" && targetDeliverable !== undefined) {
    throw new BriefTransitionError(
      "DELIVERABLE_NOT_ALLOWED",
      "Teslimat linki (deliverableUrl) yalnızca 'submitted' durumuna geçişte verilebilir"
    );
  }

  // F4: 'submitted' durumuna geçerken brief'in teslimat linki zaten tanımlı ve kilitliyse (revizyonsuz tekrar teslimat)
  if (nextStatus === "submitted" && brief.deliverableUrl) {
    throw new BriefTransitionError(
      "DELIVERABLE_LOCKED",
      "Teslimat linki temizlenmeden yeniden teslim yapılamaz"
    );
  }

  // 5. Değer doğrulaması (CB-4, CB-3, F5, F7)
  let normalizedDeliverableUrl: string | undefined;
  if (nextStatus === "submitted") {
    // CB-4 & F7: Atanmış creator'ı olmayan briefe teslimat yapılamaz
    if (!effectiveBriefCreator) {
      throw new BriefTransitionError(
        "NO_ASSIGNEE",
        "Atanmış içerik üreticisi bulunmayan bir briefe teslimat yapılamaz"
      );
    }

    // CB-3 & F1: Teslimat URL zorunluluğu
    if (!targetDeliverable) {
      throw new BriefTransitionError(
        "DELIVERABLE_INVALID_URL",
        "İçerik teslimatı için geçerli bir teslimat URL'si zorunludur"
      );
    }

    // F5: new URL ile geçerlilik, http/https protokol ve userinfo (username/password) denetimi
    try {
      const parsedUrl = new URL(targetDeliverable);
      if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") {
        throw new Error("Invalid protocol");
      }
      if (parsedUrl.username || parsedUrl.password) {
        throw new BriefTransitionError(
          "DELIVERABLE_INVALID_URL",
          "Teslimat linki kullanıcı adı veya şifre içeremez"
        );
      }
      normalizedDeliverableUrl = parsedUrl.href;
    } catch (err) {
      if (err instanceof BriefTransitionError) throw err;
      throw new BriefTransitionError(
        "DELIVERABLE_INVALID_URL",
        "Teslimat linki geçerli bir http veya https URL'si olmalıdır"
      );
    }
  }

  // 6. Revizyon kuralı (CB-2 & CB-5)
  if (brief.status === "submitted" && nextStatus === "assigned") {
    if (targetCreatorId && effectiveBriefCreator && targetCreatorId !== effectiveBriefCreator) {
      throw new BriefTransitionError(
        "ASSIGNEE_CHANGE_ON_REVISION",
        "Revizyon sırasında atanan içerik üreticisi değiştirilemez"
      );
    }
  }

  const now = new Date().toISOString();
  return {
    ...brief,
    status: nextStatus,
    assignedCreatorId: nextStatus === "assigned"
      ? (targetCreatorId ?? effectiveBriefCreator)
      : effectiveBriefCreator,
    deliverableUrl: nextStatus === "assigned"
      ? undefined // CB-5: Revizyonda önceki teslimat linki temizlenir
      : (nextStatus === "submitted" ? normalizedDeliverableUrl : brief.deliverableUrl),
    updatedAt: now
  };
}

/**
 * Gelecek Zaman ve Girdi Doğrulayıcısı (F3: özgün hata metni korunur)
 */
export function validateCreateBriefInput(input: unknown): { valid: boolean; errors?: string[] } {
  const result = BriefSchema.safeParse(input);
  if (!result.success) {
    const errorMessages = result.error.issues.map((issue) => `${issue.path.join(".")}: ${issue.message}`);
    return { valid: false, errors: errorMessages };
  }

  const deadlineDate = new Date(result.data.deadline);
  if (deadlineDate.getTime() <= Date.now()) {
    return {
      valid: false,
      errors: ["deadline: Son teslim tarihi gelecekte olmalıdır"]
    };
  }

  return { valid: true };
}
