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
 * 0006/R-2: Ayırt Edilebilir Brief Geçiş Ret Kodları ve Hata Sınıfı
 */
export const BriefTransitionErrorCodeSchema = z.enum([
  "SAME_STATUS",
  "INVALID_TRANSITION",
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
 * (4) Geçişe özgü alan kuralları (ASSIGNEE_NOT_ALLOWED, DELIVERABLE_NOT_ALLOWED, DELIVERABLE_LOCKED)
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
    if (!isAdmin && brief.assignedCreatorId && actor.userId !== brief.assignedCreatorId) {
      throw new BriefTransitionError(
        "IDOR_VIOLATION",
        "Yetkisiz işlem: Bu briefe yalnızca atanan içerik üreticisi teslimat yapabilir (IDOR koruması)"
      );
    }
  }

  // Alan normalizasyonu: boş metin = verilmemiş sayılır (Constraints)
  const rawAssignee = payload?.assignedCreatorId?.trim();
  const targetCreatorId = rawAssignee && rawAssignee.length > 0 ? rawAssignee : undefined;

  const rawDeliverable = payload?.deliverableUrl?.trim();
  const targetDeliverable = rawDeliverable && rawDeliverable.length > 0 ? rawDeliverable : undefined;

  // 4. Geçişe özgü alan kuralları (CB-2, CB-3)
  // Atama bilgisi yalnızca 'assigned' durumuna geçişte kabul edilir
  if (nextStatus !== "assigned" && targetCreatorId !== undefined) {
    throw new BriefTransitionError(
      "ASSIGNEE_NOT_ALLOWED",
      "Atama bilgisi (assignedCreatorId) yalnızca 'assigned' durumuna geçişte belirlenebilir"
    );
  }

  // 'assigned' durumuna geçerken atanan bir creator zorunludur (yeni atama veya mevcut atama)
  if (nextStatus === "assigned") {
    const effectiveCreator = targetCreatorId ?? brief.assignedCreatorId;
    if (!effectiveCreator) {
      throw new BriefTransitionError(
        "ASSIGNEE_NOT_ALLOWED",
        "Atama işlemi için geçerli bir assignedCreatorId zorunludur"
      );
    }
  }

  // Teslimat linki yalnızca 'submitted' durumuna geçişte verilebilir
  if (nextStatus !== "submitted" && targetDeliverable !== undefined) {
    throw new BriefTransitionError(
      "DELIVERABLE_NOT_ALLOWED",
      "Teslimat linki (deliverableUrl) yalnızca 'submitted' durumuna geçişte verilebilir"
    );
  }

  // 'submitted' durumuna geçerken brief'in teslimat linki zaten tanımlı ve kilitliyse (revizyonsuz tekrar teslimat)
  if (nextStatus === "submitted" && brief.deliverableUrl) {
    throw new BriefTransitionError(
      "DELIVERABLE_LOCKED",
      "submitted durumundaki bir briefin teslimat linki kilitlidir, değiştirilemez"
    );
  }

  // 5. Değer doğrulaması (CB-4, CB-3)
  if (nextStatus === "submitted") {
    // CB-4: Atanmış creator'ı olmayan briefe teslimat yapılamaz
    if (!brief.assignedCreatorId) {
      throw new BriefTransitionError(
        "NO_ASSIGNEE",
        "Atanmış içerik üreticisi bulunmayan bir briefe teslimat yapılamaz"
      );
    }

    // CB-3: Teslimat URL zorunluluğu ve http/https protokol doğrulaması
    if (!targetDeliverable) {
      throw new BriefTransitionError(
        "DELIVERABLE_INVALID_URL",
        "İçerik teslimatı için geçerli bir teslimat URL'si zorunludur"
      );
    }

    try {
      const parsedUrl = new URL(targetDeliverable);
      if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") {
        throw new Error("Invalid protocol");
      }
    } catch {
      throw new BriefTransitionError(
        "DELIVERABLE_INVALID_URL",
        "Teslimat linki geçerli bir http veya https URL'si olmalıdır"
      );
    }
  }

  // 6. Revizyon kuralı (CB-2 & CB-5)
  if (brief.status === "submitted" && nextStatus === "assigned") {
    if (targetCreatorId && brief.assignedCreatorId && targetCreatorId !== brief.assignedCreatorId) {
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
      ? (targetCreatorId ?? brief.assignedCreatorId)
      : brief.assignedCreatorId,
    deliverableUrl: nextStatus === "assigned"
      ? undefined // CB-5: Revizyonda önceki teslimat linki temizlenir
      : (nextStatus === "submitted" ? targetDeliverable : brief.deliverableUrl),
    updatedAt: now
  };
}

/**
 * Gelecek Zaman ve Girdi Doğrulayıcısı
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
      errors: ["deadline: Teslim tarihi gelecekte bir zaman olmalıdır"]
    };
  }

  return { valid: true };
}
