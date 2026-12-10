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

/** `force` only from the unknown state, after its own confirmation (R-7a, G-4) */
export const DraftSendInputSchema = z.object({ force: z.boolean().optional() }).strict();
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
  "BRAND_EMAIL_MISSING",
  "DRAFT_ALREADY_SENT",
  "DRAFT_SEND_IN_PROGRESS",
  "DRAFT_SEND_UNKNOWN",
  "DRAFT_NOT_UNKNOWN",
]);
export type GmailReasonCode = z.infer<typeof GmailReasonCodeSchema>;

/** Why an approved e-mail draft cannot be sent from the screen (AC-5); null = it can. */
export function sendBlocker(input: {
  channel: "email" | "dm";
  status: "draft" | "approved";
  sendState: SendState | null;
  brandEmail: string;
  gmail: GmailStatus;
  manager: boolean;
}): "role" | "dm" | "unapproved" | "sent" | "unknown" | "sending" | "no_email" | "not_linked" | "broken" | null {
  if (input.channel !== "email") return "dm";
  if (input.status !== "approved") return "unapproved";
  if (input.sendState === "sent") return "sent";
  if (input.sendState === "unknown") return "unknown";
  if (input.sendState === "sending") return "sending";
  if (!input.manager) return "role";
  if (!input.brandEmail.trim()) return "no_email";
  if (input.gmail === "not_linked") return "not_linked";
  if (input.gmail === "broken") return "broken";
  return null;
}
