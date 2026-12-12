import { z } from "zod";

/**
 * Spec 0014 — the company's Gmail connection and sending an approved e-mail draft (ADR 0005).
 * The server (services/api) is the authority; no access information ever appears in these shapes.
 */

/** not_linked: no account · linked: can send · broken: Google refused access, a manager reconnects (R-3) */
export const GmailStatusSchema = z.enum(["not_linked", "linked", "broken"]);
export type GmailStatus = z.infer<typeof GmailStatusSchema>;

export const GMAIL_STATUS_LABELS: Record<GmailStatus, string> = {
  not_linked: "Bağlı değil",
  linked: "Bağlı",
  broken: "Bağlantı koptu",
};

export const GmailConnectionSchema = z
  .object({
    status: GmailStatusSchema,
    /** the connected address; null when not linked */
    address: z.string().nullable(),
    /** G-5: the sender name is the company's name */
    senderName: z.string(),
    /** G-6: a record; kept when the member leaves or their role changes */
    linkedBy: z.string().nullable(),
    linkedAt: z.string().nullable(),
    /** false when the member who linked is no longer in this company */
    linkedByActive: z.boolean(),
    /** spec 0016 R-7: the connection may also read message headers (ADR 0006); false on a 0014
     * connection or when the permission was unticked on Google's screen (G-5) */
    readGranted: z.boolean().default(false),
    /** spec 0017 R-12 (ADR 0007): gmail.readonly too, so a reply draft may read the reply's text;
     * false on a connection made before 0017 until it is reconnected */
    textReadGranted: z.boolean().default(false),
    /** spec 0016 R-4: the last complete reply check of this company; kept after removal (G-8) */
    repliesCheckedAt: z.string().nullable().default(null),
  })
  .strict();
export type GmailConnection = z.infer<typeof GmailConnectionSchema>;

export const GmailConnectionResponseSchema = z.object({ connection: GmailConnectionSchema }).strict();
export const GmailConnectStartSchema = z.object({ authorizationUrl: z.string().url() }).strict();
/** R-2: the panel side is always deleted; `revokeFailed` says Google's permission could not be withdrawn */
export const GmailRemoveResponseSchema = z
  .object({ connection: GmailConnectionSchema, revokeFailed: z.boolean() })
  .strict();

/** The result the callback hands back to the panel in `?gmail=` (AC-1). */
export const GmailReturnSchema = z.enum(["connected", "denied", "failed"]);
export type GmailReturn = z.infer<typeof GmailReturnSchema>;

/** sending: in flight · sent: done · unknown: timed out, the result is not known (R-7a) */
export const SendStateSchema = z.enum(["sending", "sent", "unknown"]);
export type SendState = z.infer<typeof SendStateSchema>;

/** Spec 0015 C-7: a send names its recipients, chosen from the brand's contacts; the server checks
 * each one is still a contact. `force` (only from the unknown state, R-7a) may name none: it then goes
 * to the unknown attempt's own recipients, checked again (G-4); after "Alıcılar değişti" it names the
 * ones chosen again from the current list (plan A-1). To and CC always come together. */
export const DraftSendInputSchema = z
  .object({
    to: z.array(z.string()).optional(),
    cc: z.array(z.string()).optional(),
    force: z.boolean().optional(),
  })
  .strict()
  .refine((v) => (v.to === undefined) === (v.cc === undefined))
  .refine((v) => v.force === true || v.to !== undefined);
export type DraftSendInput = z.infer<typeof DraftSendInputSchema>;

/** The timeout of one send; past it the result is unknown (spec Constraints). */
export const GMAIL_SEND_TIMEOUT_SECONDS = 30;

export const GmailReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "BRAND_NOT_FOUND",
  "DRAFT_NOT_FOUND",
  "ROLE_FORBIDDEN",
  "VALIDATION_FAILED",
  "GMAIL_UNAVAILABLE",
  "GMAIL_NOT_LINKED",
  "GMAIL_BROKEN",
  "GMAIL_REJECTED",
  "GMAIL_NETWORK",
  "GMAIL_LIMIT",
  "GMAIL_SEND_UNKNOWN",
  "DRAFT_NOT_APPROVED",
  "DRAFT_NOT_EMAIL",
  "BRAND_NO_CONTACTS",
  "RECIPIENTS_CHANGED",
  "DRAFT_ALREADY_SENT",
  "DRAFT_SEND_IN_PROGRESS",
  "DRAFT_SEND_UNKNOWN",
  "DRAFT_NOT_UNKNOWN",
  "GMAIL_READ_NOT_GRANTED",
  "REPLIES_CHECK_FAILED",
]);
export type GmailReasonCode = z.infer<typeof GmailReasonCodeSchema>;

/** Why an approved e-mail draft cannot be sent from the screen (AC-5); null = it can. */
export function sendBlocker(input: {
  channel: "email" | "dm";
  status: "draft" | "approved";
  sendState: SendState | null;
  /** spec 0015 CB-5: how many contacts the brand has */
  contactCount: number;
  gmail: GmailStatus;
  manager: boolean;
}): "role" | "dm" | "unapproved" | "sent" | "unknown" | "sending" | "no_contacts" | "not_linked" | "broken" | null {
  if (input.channel !== "email") return "dm";
  if (input.status !== "approved") return "unapproved";
  if (input.sendState === "sent") return "sent";
  if (input.sendState === "unknown") return "unknown";
  if (input.sendState === "sending") return "sending";
  if (!input.manager) return "role";
  if (input.contactCount === 0) return "no_contacts";
  if (input.gmail === "not_linked") return "not_linked";
  if (input.gmail === "broken") return "broken";
  return null;
}

/** Spec 0016 (ADR 0006): replies to a sent e-mail, read from the headers of its Gmail thread only. */
export const REPLY_WINDOW_DAYS = 60;
export const REPLY_CHECK_TIMEOUT_SECONDS = 30;

/** untracked: sent before 0016 or marked sent by hand (G-2) · expired: over 60 days · other_account:
 * sent from an account no longer connected (G-7) · tracked: checked */
export const ReplyTrackingSchema = z.enum(["untracked", "expired", "other_account", "tracked"]);
export type ReplyTracking = z.infer<typeof ReplyTrackingSchema>;

/** What the panel keeps of a sent draft's replies (R-3): never the text, the subject or a name. */
export const DraftReplySchema = z
  .object({
    tracking: ReplyTrackingSchema,
    count: z.number().int().min(0),
    /** the latest reply's sender address */
    lastFrom: z.string().nullable(),
    lastAt: z.string().nullable(),
    /** every reply so far is an automatic one (G-3) */
    auto: z.boolean(),
    /** a delivery failure notice arrived (G-4); not counted as a reply */
    bounced: z.boolean(),
    /** opens the thread in Gmail; null when untracked */
    gmailUrl: z.string().nullable(),
  })
  .strict();
export type DraftReply = z.infer<typeof DraftReplySchema>;

export const RepliesCheckResponseSchema = z
  .object({
    /** the last complete check */
    repliesCheckedAt: z.string().nullable(),
    /** true when this request did not go to Gmail (a check ran less than a minute ago) */
    throttled: z.boolean(),
  })
  .strict();
export type RepliesCheckResponse = z.infer<typeof RepliesCheckResponseSchema>;

/** R-6: a real (not only automatic) reply to a brand still at Aday or İletişime geçildi suggests
 * Görüşülüyor; the stage never changes by itself. */
export function replyStageSuggestion(
  stage: "candidate" | "contacted" | "negotiating" | "agreed" | "completed" | "declined",
  reply: DraftReply | null,
): boolean {
  if (reply === null || reply.count === 0 || reply.auto) return false;
  return stage === "candidate" || stage === "contacted";
}
