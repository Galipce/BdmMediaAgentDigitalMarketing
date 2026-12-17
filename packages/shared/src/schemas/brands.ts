import { z } from "zod";

/**
 * Spec 0012 — the brand pipeline (marka hattı) of a creator workspace.
 * The server (services/api) is the authority; these schemas shape the web client's requests and read
 * the responses. Limits and reason codes mirror services/api/app/brand_rules.py.
 */

export const BRAND_LIMITS = {
  nameMin: 1,
  nameMax: 80,
  instagramMax: 30,
  emailMax: 254,
  websiteMax: 2048,
  categoryMax: 40,
  noteMax: 2000,
  /** spec 0019 R-1, C-1: product/service, target audience, brand tone and values */
  productMax: 300,
  audienceMax: 300,
  toneMax: 300,
} as const;

/** Spec 0019 R-1: the three optional fields that feed the collaboration proposal, with their labels. */
export const BRAND_PROFILE_FIELDS = ["product", "audience", "tone"] as const;
export type BrandProfileField = (typeof BRAND_PROFILE_FIELDS)[number];
export const BRAND_PROFILE_LABELS: Record<BrandProfileField, string> = {
  product: "Ürün/hizmet",
  audience: "Hedef kitle",
  tone: "Marka tonu ve değerleri",
};

export const BrandStageSchema = z.enum(["candidate", "contacted", "negotiating", "agreed", "completed", "declined"]);
export type BrandStage = z.infer<typeof BrandStageSchema>;

/** The fixed stages in pipeline order, with their Turkish labels (R-3). */
export const BRAND_STAGES: readonly BrandStage[] = BrandStageSchema.options;
export const BRAND_STAGE_LABELS: Record<BrandStage, string> = {
  candidate: "Aday",
  contacted: "İletişime geçildi",
  negotiating: "Görüşülüyor",
  agreed: "Anlaşıldı",
  completed: "Tamamlandı",
  declined: "Olumsuz",
};

export const INSTAGRAM_PATTERN = /^@?[A-Za-z0-9._]{1,30}$/;
/** Review round 1 L-1: no character that would add mailto: parameters or recipients (? & # % / , ;). */
export const EMAIL_PATTERN = /^[^@\s?&#%/,;]+@[^@\s?&#%/,;]+\.[^@\s?&#%/,;]+$/;
export const WEBSITE_PATTERN = /^https?:\/\/\S+$/i;

const optionalText = (max: number) => z.string().trim().max(max);

const brandFields = {
  name: z.string().trim().min(BRAND_LIMITS.nameMin).max(BRAND_LIMITS.nameMax),
  // empty text clears an optional field; a value must match its pattern
  instagram: z.string().trim().max(BRAND_LIMITS.instagramMax + 1).refine((v) => v === "" || INSTAGRAM_PATTERN.test(v)),
  email: optionalText(BRAND_LIMITS.emailMax).refine((v) => v === "" || EMAIL_PATTERN.test(v)),
  website: optionalText(BRAND_LIMITS.websiteMax).refine((v) => v === "" || WEBSITE_PATTERN.test(v)),
  category: optionalText(BRAND_LIMITS.categoryMax),
  note: optionalText(BRAND_LIMITS.noteMax),
  product: optionalText(BRAND_LIMITS.productMax),
  audience: optionalText(BRAND_LIMITS.audienceMax),
  tone: optionalText(BRAND_LIMITS.toneMax),
};

export const BrandInputSchema = z
  .object({
    name: brandFields.name,
    instagram: brandFields.instagram.optional(),
    email: brandFields.email.optional(),
    website: brandFields.website.optional(),
    category: brandFields.category.optional(),
    note: brandFields.note.optional(),
    product: brandFields.product.optional(),
    audience: brandFields.audience.optional(),
    tone: brandFields.tone.optional(),
    stage: BrandStageSchema.optional(),
  })
  .strict();
export type BrandInput = z.infer<typeof BrandInputSchema>;

/** Editing never changes the stage (AC-5): the stage has its own request. Spec 0015 G-2: nor the
 * e-mail — after creation the addresses are the brand's contacts, managed on their own. */
export const BrandEditSchema = z
  .object({
    name: brandFields.name.optional(),
    instagram: brandFields.instagram.optional(),
    website: brandFields.website.optional(),
    category: brandFields.category.optional(),
    note: brandFields.note.optional(),
    product: brandFields.product.optional(),
    audience: brandFields.audience.optional(),
    tone: brandFields.tone.optional(),
  })
  .strict();
export type BrandEdit = z.infer<typeof BrandEditSchema>;

export const BrandStageInputSchema = z.object({ to: BrandStageSchema, expectedStage: BrandStageSchema }).strict();
export type BrandStageInput = z.infer<typeof BrandStageInputSchema>;

/** A row of the list: no e-mail and no note (they are personal data and the list does not show them). */
export const BrandSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  instagram: z.string(),
  category: z.string(),
  stage: BrandStageSchema,
  updatedAt: z.string(),
  /** spec 0016 R-5: the latest reply to this brand's sent e-mails ("Cevap geldi"); null = none */
  lastReplyAt: z.string().nullable().default(null),
});
export type BrandSummary = z.infer<typeof BrandSummarySchema>;

/** Spec 0015: a contact of the brand (personal data, CB-8). The primary one is listed first (G-8). */
export const ContactSchema = z
  .object({
    id: z.string(),
    email: z.string(),
    /** optional label ("Ayşe — PR"); empty when not given. Shown in the panel only, never sent (G-5) */
    name: z.string(),
    primary: z.boolean(),
  })
  .strict();
export type Contact = z.infer<typeof ContactSchema>;

export const BrandSchema = BrandSummarySchema.extend({
  website: z.string(),
  note: z.string(),
  // spec 0019 R-1: defaulted so an answer from before 0019 still reads
  product: z.string().default(""),
  audience: z.string().default(""),
  tone: z.string().default(""),
  createdAt: z.string(),
});
export type Brand = z.infer<typeof BrandSchema>;

/** One line of the stage history; `from` is null on the "Eklendi" line (R-4). */
export const BrandEventSchema = z.object({
  id: z.string(),
  from: BrandStageSchema.nullable(),
  to: BrandStageSchema,
  by: z.string(),
  at: z.string(),
});
export type BrandEvent = z.infer<typeof BrandEventSchema>;

export const BrandListResponseSchema = z.object({ brands: z.array(BrandSummarySchema) });
export type BrandListResponse = z.infer<typeof BrandListResponseSchema>;
export const BrandDetailResponseSchema = z.object({
  brand: BrandSchema,
  history: z.array(BrandEventSchema),
  contacts: z.array(ContactSchema),
});
export type BrandDetailResponse = z.infer<typeof BrandDetailResponseSchema>;

export const BrandReasonCodeSchema = z.enum([
  "BRAND_NOT_FOUND",
  "BRAND_TAKEN",
  "BRAND_STAGE_CHANGED",
  "ROLE_FORBIDDEN",
  "VALIDATION_FAILED",
  "WORKSPACE_NOT_FOUND",
]);
export type BrandReasonCode = z.infer<typeof BrandReasonCodeSchema>;
