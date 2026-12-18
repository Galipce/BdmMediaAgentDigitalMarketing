import { z } from "zod";
import { ContactSchema, EMAIL_PATTERN, type Contact } from "./brands.ts";

/**
 * Spec 0015 — a brand's contacts and choosing the recipients of a send.
 * The server (services/api) is the authority; limits and reason codes mirror
 * services/api/app/contact_rules.py.
 */

export const CONTACT_LIMITS = {
  emailMax: 254,
  nameMax: 60,
  /** C-4: contacts per brand */
  perBrand: 5,
  /** C-4: To + CC of one e-mail */
  recipientsMax: 5,
} as const;

const email = z.string().trim().min(1).max(CONTACT_LIMITS.emailMax).refine((v) => EMAIL_PATTERN.test(v));
const name = z.string().trim().max(CONTACT_LIMITS.nameMax);

export const ContactInputSchema = z.object({ email, name: name.optional() }).strict();
export type ContactInput = z.infer<typeof ContactInputSchema>;

/** Last save wins (G-6); a field left out stays as it is. */
export const ContactEditSchema = z.object({ email: email.optional(), name: name.optional() }).strict();
export type ContactEdit = z.infer<typeof ContactEditSchema>;

/** Every change answers with the brand's whole list, in its order (G-8). */
export const ContactListResponseSchema = z.object({ contacts: z.array(ContactSchema) });

/** The duplicate rule (CB-2): case and surrounding spaces do not count. */
export function contactKey(address: string): string {
  return address.trim().toLowerCase();
}

export const ContactReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "BRAND_NOT_FOUND",
  "CONTACT_NOT_FOUND",
  "CONTACT_EMAIL_TAKEN",
  "CONTACT_LIMIT",
  "ROLE_FORBIDDEN",
  "VALIDATION_FAILED",
]);
export type ContactReasonCode = z.infer<typeof ContactReasonCodeSchema>;

/** One contact's line in the confirmation step (C-3). */
export type RecipientChoice = "to" | "cc" | "none";

/** C-3: on opening, the primary contact is To and every other one is left out. */
export function defaultChoices(contacts: readonly Contact[], preferredTo?: string | null): Record<string, RecipientChoice> {
  // spec 0017 R-11: a reply draft opens with the replier as To when the replier is a contact
  const key = preferredTo?.trim().toLowerCase();
  const preferred = key ? contacts.find((c) => c.email.trim().toLowerCase() === key) : undefined;
  const out: Record<string, RecipientChoice> = {};
  for (const c of contacts) out[c.id] = (preferred ? c.id === preferred.id : c.primary) ? "to" : "none";
  return out;
}

/** The addresses a choice sends to, in list order, and why "Gönder" cannot work yet (CB-4). */
export function pickRecipients(
  contacts: readonly Contact[],
  choices: Readonly<Record<string, RecipientChoice>>,
): { to: string[]; cc: string[]; problem: "no_to" | "too_many" | null } {
  const to = contacts.filter((c) => choices[c.id] === "to").map((c) => c.email);
  const cc = contacts.filter((c) => choices[c.id] === "cc").map((c) => c.email);
  const problem = to.length === 0 ? "no_to" : to.length + cc.length > CONTACT_LIMITS.recipientsMax ? "too_many" : null;
  return { to, cc, problem };
}
