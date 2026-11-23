import { z } from "zod";
import { BriefCategorySchema, BriefStatusSchema } from "./collab.ts";

/**
 * Spec 0009 — persistent briefs API contract (requests + responses).
 * The server (services/api) is the authority; these schemas let the web client
 * shape requests and read responses. `BriefSchema` in collab.ts stays as it is.
 */

export const BRIEF_LIMITS = {
  titleMin: 3,
  titleMax: 120,
  descriptionMin: 10,
  descriptionMax: 5000,
  budgetMinCents: 100,
  budgetMaxCents: 1_000_000_000,
  guidelinesMax: 10,
  guidelineMax: 300,
  deadlineMinHours: 24,
  deadlineMaxDays: 365,
} as const;

/** ISO 8601 with an explicit offset (Z or ±hh:mm); a naive local time is invalid. */
const OffsetDateTime = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/, {
    message: "Son teslim tarihi saat dilimi içeren geçerli bir tarih olmalıdır.",
  });

export const BriefCreateInputSchema = z
  .object({
    title: z.string().trim().min(BRIEF_LIMITS.titleMin).max(BRIEF_LIMITS.titleMax),
    description: z
      .string()
      .trim()
      .min(BRIEF_LIMITS.descriptionMin)
      .max(BRIEF_LIMITS.descriptionMax),
    category: BriefCategorySchema,
    budgetCents: z
      .number()
      .int()
      .min(BRIEF_LIMITS.budgetMinCents)
      .max(BRIEF_LIMITS.budgetMaxCents),
    deadline: OffsetDateTime,
    guidelines: z
      .array(z.string().trim().min(1).max(BRIEF_LIMITS.guidelineMax))
      .max(BRIEF_LIMITS.guidelinesMax)
      .default([]),
    publish: z.boolean().optional(),
  })
  .strict();
export type BriefCreateInput = z.infer<typeof BriefCreateInputSchema>;

export const BriefEditInputSchema = BriefCreateInputSchema.omit({ publish: true })
  .partial()
  .strict();
export type BriefEditInput = z.infer<typeof BriefEditInputSchema>;

export const BriefTransitionInputSchema = z
  .object({
    to: BriefStatusSchema,
    expectedStatus: BriefStatusSchema,
    assignedCreatorId: z.string().optional(),
    deliverableUrl: z.string().optional(),
  })
  .strict();
export type BriefTransitionInput = z.infer<typeof BriefTransitionInputSchema>;

export const BriefViewSchema = z.object({
  id: z.string(),
  title: z.string(),
  description: z.string(),
  category: BriefCategorySchema,
  budgetCents: z.number().int(),
  deadline: z.string(),
  status: BriefStatusSchema,
  guidelines: z.array(z.string()),
  createdAt: z.string(),
  updatedAt: z.string(),
  assignedCreatorId: z.string().optional(),
  assignedCreatorEmail: z.string().optional(),
  deliverableUrl: z.string().optional(),
  applicantCount: z.number().int().optional(),
  myApplication: z
    .object({ status: z.literal("active"), appliedAt: z.string() })
    .optional(),
});
export type BriefView = z.infer<typeof BriefViewSchema>;

export const BriefResponseSchema = z.object({ brief: BriefViewSchema });
export const BriefListResponseSchema = z.object({ briefs: z.array(BriefViewSchema) });

export const ApplicantSchema = z.object({
  creatorId: z.string(),
  email: z.string(),
  appliedAt: z.string(),
});
export type Applicant = z.infer<typeof ApplicantSchema>;
export const ApplicantsResponseSchema = z.object({ applicants: z.array(ApplicantSchema) });

export const ApplicationOutcomeSchema = z.enum([
  "pending",
  "selected",
  "not_selected",
  "brief_cancelled",
  "withdrawn",
]);
export type ApplicationOutcome = z.infer<typeof ApplicationOutcomeSchema>;

export const MyApplicationSchema = z.object({
  outcome: ApplicationOutcomeSchema,
  title: z.string(),
  category: BriefCategorySchema,
  budgetCents: z.number().int(),
  deadline: z.string(),
  appliedAt: z.string(),
  briefVisible: z.boolean(),
  briefId: z.string().optional(),
  briefStatus: BriefStatusSchema.optional(),
});
export type MyApplication = z.infer<typeof MyApplicationSchema>;
export const MyApplicationsResponseSchema = z.object({
  applications: z.array(MyApplicationSchema),
});

export const BriefApiReasonCodeSchema = z.enum([
  "VALIDATION_FAILED",
  "TITLE_LENGTH",
  "DESCRIPTION_LENGTH",
  "CATEGORY_INVALID",
  "BUDGET_RANGE",
  "BUDGET_NOT_INTEGER",
  "DEADLINE_RANGE",
  "DEADLINE_INVALID",
  "GUIDELINES_COUNT",
  "GUIDELINE_LENGTH",
  "FIELD_NULL",
  "FIELD_UNKNOWN",
  "FIELD_TYPE",
  "BRIEF_NOT_FOUND",
  "UNAUTHORIZED_ROLE",
  "BRIEF_LOCKED",
  "BRIEF_CHANGED",
  "BRIEF_NOT_OPEN",
  "DEADLINE_PASSED",
  "ALREADY_APPLIED",
  "NOT_AN_APPLICANT",
  "WITHDRAW_NOT_ALLOWED",
  "SAME_STATUS",
  "INVALID_TRANSITION",
  "ASSIGNEE_REQUIRED",
  "ASSIGNEE_NOT_ALLOWED",
  "ASSIGNEE_CHANGE_ON_REVISION",
  "DELIVERABLE_NOT_ALLOWED",
  "DELIVERABLE_LOCKED",
  "DELIVERABLE_INVALID_URL",
  "NO_ASSIGNEE",
  "IDOR_VIOLATION",
  "UNAUTHENTICATED",
  "SESSION_EXPIRED",
  "SESSION_REVOKED",
]);
export type BriefApiReasonCode = z.infer<typeof BriefApiReasonCodeSchema>;

export const BriefApiErrorSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    details: z
      .array(z.object({ field: z.string(), code: z.string(), message: z.string() }))
      .default([]),
  }),
  brief: BriefViewSchema.optional(),
});
export type BriefApiError = z.infer<typeof BriefApiErrorSchema>;
