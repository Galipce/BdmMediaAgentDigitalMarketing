import { z } from "zod";
import { DraftReplySchema, SendStateSchema } from "./gmail.ts";

/** Spec 0013: AI e-mail / Instagram DM drafts for a brand (ADR 0004). Limits are after trimming. */
export const OUTREACH_LIMITS = {
  instructionMax: 500,
  subjectMin: 1,
  subjectMax: 150,
  emailBodyMin: 1,
  emailBodyMax: 5000,
  dmBodyMin: 1,
  dmBodyMax: 1000,
  dailyDrafts: 30,
} as const;

export const OutreachChannelSchema = z.enum(["email", "dm"]);
export type OutreachChannel = z.infer<typeof OutreachChannelSchema>;
export const OutreachLanguageSchema = z.enum(["tr", "en"]);
export type OutreachLanguage = z.infer<typeof OutreachLanguageSchema>;
export const DraftStatusSchema = z.enum(["draft", "approved"]);
export type DraftStatus = z.infer<typeof DraftStatusSchema>;

export const OUTREACH_CHANNEL_LABELS: Record<OutreachChannel, string> = { email: "E-posta", dm: "Instagram DM" };
export const OUTREACH_LANGUAGE_LABELS: Record<OutreachLanguage, string> = { tr: "Türkçe", en: "İngilizce" };
export const DRAFT_STATUS_LABELS: Record<DraftStatus, string> = { draft: "Taslak", approved: "Onaylandı" };

/** Generate a draft (R-2): the language defaults to Turkish on the server. */
export const DraftGenerateInputSchema = z
  .object({
    channel: OutreachChannelSchema,
    language: OutreachLanguageSchema.optional(),
    instruction: z.string().trim().max(OUTREACH_LIMITS.instructionMax).optional(),
    /** spec 0019 R-11: base the draft on the brand's proposal (fit summary + ideas); ignored when
     * the brand has none. Absent or false: the 0013 request, unchanged */
    useProposal: z.boolean().optional(),
  })
  .strict();
export type DraftGenerateInput = z.infer<typeof DraftGenerateInputSchema>;

/** Edit a draft's text (R-4). A DM has no subject; the channel-specific body limit is checked by
 * `draftTextProblems`, since the schema does not know the draft's channel. */
export const DraftEditInputSchema = z
  .object({
    subject: z.string().trim().max(OUTREACH_LIMITS.subjectMax).optional(),
    body: z.string().trim().max(OUTREACH_LIMITS.emailBodyMax).optional(),
  })
  .strict();
export type DraftEditInput = z.infer<typeof DraftEditInputSchema>;

export const DraftApproveInputSchema = z.object({ expectedVersion: z.number().int().min(1) }).strict();
export type DraftApproveInput = z.infer<typeof DraftApproveInputSchema>;

/** The text rules of one channel, shared by the form and the server's messages (AC-4). */
export function draftTextProblems(channel: OutreachChannel, subject: string, body: string): { subject?: string; body?: string } {
  const out: { subject?: string; body?: string } = {};
  const s = subject.trim();
  const b = body.trim();
  if (channel === "email") {
    if (s.length < OUTREACH_LIMITS.subjectMin || s.length > OUTREACH_LIMITS.subjectMax) {
      out.subject = `Konu 1 ile 150 karakter arasında olmalı (şu an ${s.length}).`;
    }
    if (b.length < OUTREACH_LIMITS.emailBodyMin || b.length > OUTREACH_LIMITS.emailBodyMax) {
      out.body = `Metin 1 ile 5000 karakter arasında olmalı (şu an ${b.length}).`;
    }
  } else {
    if (s.length > 0) out.subject = "Instagram DM taslağının konusu olmaz.";
    if (b.length < OUTREACH_LIMITS.dmBodyMin || b.length > OUTREACH_LIMITS.dmBodyMax) {
      out.body = `DM metni 1 ile 1000 karakter arasında olmalı (şu an ${b.length}).`;
    }
  }
  return out;
}

export const DraftSchema = z.object({
  id: z.string(),
  brandId: z.string(),
  channel: OutreachChannelSchema,
  language: OutreachLanguageSchema,
  instruction: z.string(),
  subject: z.string(),
  body: z.string(),
  status: DraftStatusSchema,
  version: z.number().int(),
  createdBy: z.string(),
  createdAt: z.string(),
  updatedAt: z.string(),
  approvedBy: z.string().nullable(),
  approvedAt: z.string().nullable(),
  // spec 0014: the Gmail send record; defaulted so a 0013-shaped answer still reads (R-6, R-7a)
  sendState: SendStateSchema.nullable().default(null),
  sentBy: z.string().nullable().default(null),
  sentAt: z.string().nullable().default(null),
  // spec 0015 C-6: the To and CC addresses as they were at send time, kept as they are
  sentTo: z.array(z.string()).default([]),
  sentCc: z.array(z.string()).default([]),
  sentManually: z.boolean().default(false),
  // spec 0016: replies to the sent e-mail; null until sent
  reply: DraftReplySchema.nullable().default(null),
  // spec 0017 R-10: a reply draft answers the latest reply of a sent draft; never the reply's text
  replyOf: z
    .object({
      draftId: z.string().nullable(),
      /** when the answered reply arrived */
      at: z.string().nullable(),
      /** who wrote the latest reply of the answered e-mail (R-11: the To default when a contact) */
      from: z.string().nullable(),
    })
    .nullable()
    .default(null),
  // spec 0019 R-12: the proposal (its generation time) this draft was based on; kept as it was
  basedOnProposalAt: z.string().nullable().default(null),
});
export type Draft = z.infer<typeof DraftSchema>;

/** A list row: the text is shortened to a preview. */
export const DraftSummarySchema = DraftSchema.omit({ body: true, instruction: true }).extend({ preview: z.string() });
export type DraftSummary = z.infer<typeof DraftSummarySchema>;

export const OutreachQuotaSchema = z.object({
  used: z.number().int(),
  limit: z.number().int(),
  remaining: z.number().int(),
  /** the next Europe/Istanbul midnight, ISO */
  resetsAt: z.string(),
});
export type OutreachQuota = z.infer<typeof OutreachQuotaSchema>;

export const DraftListResponseSchema = z.object({
  drafts: z.array(DraftSummarySchema),
  quota: OutreachQuotaSchema,
  /** G-4: the workspace has no description, so drafts stay generic */
  companyDescriptionEmpty: z.boolean(),
  /** spec 0019 R-11: the brand's proposal time; null = none, the "Öneriye dayandır" option hides */
  proposalAt: z.string().nullable().default(null),
});
export type DraftListResponse = z.infer<typeof DraftListResponseSchema>;
export const DraftResponseSchema = z.object({ draft: DraftSchema, quota: OutreachQuotaSchema.optional() });
export type DraftResponse = z.infer<typeof DraftResponseSchema>;

/** Spec 0017 R-7, R-9: prepare a reply draft; always an e-mail, Turkish unless chosen (G-5). */
export const ReplyDraftInputSchema = z
  .object({
    language: OutreachLanguageSchema.optional(),
    instruction: z.string().trim().max(OUTREACH_LIMITS.instructionMax).optional(),
  })
  .strict();
export type ReplyDraftInput = z.infer<typeof ReplyDraftInputSchema>;

/** R-13: `truncated` — the reply was over 5000 characters; the model got the first 5000. */
export const ReplyDraftResponseSchema = z.object({
  draft: DraftSchema,
  quota: OutreachQuotaSchema,
  truncated: z.boolean(),
});
export type ReplyDraftResponse = z.infer<typeof ReplyDraftResponseSchema>;

export const REPLY_TEXT_MAX = 5000;

/** Why "Cevap taslağı hazırla" is not offered on a sent e-mail (AC-7, AC-11, AC-13); null = it is. */
export function replyDraftBlocker(input: {
  draft: Pick<Draft, "channel" | "sendState" | "reply">;
  canWrite: boolean;
  gmail: { status: "not_linked" | "linked" | "broken"; textReadGranted: boolean } | null;
}): "role" | "no_reply" | "only_auto" | "not_linked" | "broken" | "no_read" | null {
  const { draft, gmail } = input;
  if (!input.canWrite) return "role";
  const r = draft.reply;
  if (draft.channel !== "email" || draft.sendState !== "sent" || !r || r.tracking === "untracked" || r.tracking === "other_account") {
    return "no_reply";
  }
  if (r.count === 0) return "no_reply";
  if (r.auto) return "only_auto";
  if (!gmail || gmail.status === "not_linked") return "not_linked";
  if (gmail.status === "broken") return "broken";
  if (!gmail.textReadGranted) return "no_read";
  return null;
}

export const OutreachReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "BRAND_NOT_FOUND",
  "DRAFT_NOT_FOUND",
  "DRAFT_APPROVED",
  "DRAFT_CHANGED",
  "DAILY_LIMIT_REACHED",
  "AI_TIMEOUT",
  "AI_UNAVAILABLE",
  "AI_REFUSED",
  "AI_BAD_OUTPUT",
  "ROLE_FORBIDDEN",
  "VALIDATION_FAILED",
  // spec 0017 R-13: a reply draft
  "REPLY_NOT_FOUND",
  "REPLY_ONLY_AUTO",
  "REPLY_EMPTY",
  "REPLY_READ_FAILED",
  "GMAIL_READ_NOT_GRANTED",
  "GMAIL_NOT_LINKED",
  "GMAIL_BROKEN",
  "GMAIL_UNAVAILABLE",
]);
export type OutreachReasonCode = z.infer<typeof OutreachReasonCodeSchema>;
