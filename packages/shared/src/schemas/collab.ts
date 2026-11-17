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
  submitted: ["approved", "assigned", "cancelled"],
  approved: ["completed"],
  completed: [],
  cancelled: []
};

export function canTransitionBriefStatus(from: BriefStatus, to: BriefStatus): boolean {
  if (from === to) return true;
  const allowed = ALLOWED_TRANSITIONS[from];
  return allowed ? allowed.includes(to) : false;
}

/**
 * İş Kuralları ve Rol Yetkilendirme Motoru
 */
export function transitionBrief(
  brief: Brief,
  nextStatus: BriefStatus,
  actor: { role: UserRole; userId: string },
  payload?: { deliverableUrl?: string; assignedCreatorId?: string }
): Brief {
  // 1. Durum geçiş kuralı
  if (!canTransitionBriefStatus(brief.status, nextStatus)) {
    throw new Error(`Geçersiz durum geçişi: '${brief.status}' -> '${nextStatus}'`);
  }

  // 2. Rol bazlı yetkilendirme (OWASP Authz)
  if (nextStatus === "published" || nextStatus === "assigned" || nextStatus === "approved" || nextStatus === "completed") {
    if (actor.role !== "brand" && actor.role !== "admin") {
      throw new Error(`Yetkisiz işlem: '${nextStatus}' durumu için 'brand' rolü zorunludur`);
    }
  }

  if (nextStatus === "submitted") {
    if (actor.role !== "creator" && actor.role !== "admin") {
      throw new Error("Yetkisiz işlem: İçerik teslimatı yalnızca 'creator' tarafından yapılabilir");
    }
    if (!payload?.deliverableUrl) {
      throw new Error("İçerik teslimatı için geçerli bir teslimat URL'si zorunludur");
    }
  }

  const now = new Date().toISOString();
  return {
    ...brief,
    status: nextStatus,
    assignedCreatorId: payload?.assignedCreatorId ?? brief.assignedCreatorId,
    deliverableUrl: payload?.deliverableUrl ?? brief.deliverableUrl,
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
    return { valid: false, errors: ["deadline: Son teslim tarihi gelecekte olmalıdır"] };
  }

  return { valid: true };
}
