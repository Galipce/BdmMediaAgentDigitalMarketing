// Spec 0014 web tests: a Gmail connection and a fake Gmail API; send calls for the fake outreach API.
// Not a test file.
import type { Draft, GmailConnection } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";
import { makeDraft } from "./outreach-fixtures.ts";

export function connection(extra: Partial<GmailConnection> = {}): GmailConnection {
  return {
    status: "linked",
    address: "thedidivibe@gmail.com",
    senderName: "thedidivibe",
    linkedBy: "sahip@ornek.com",
    linkedAt: "2026-12-10T11:05:00Z",
    linkedByActive: true,
    ...extra,
  };
}

export const NOT_LINKED = connection({ status: "not_linked", address: null, linkedBy: null, linkedAt: null, linkedByActive: false });

/** An in-memory Gmail API; `log` records the calls; each method can be overridden. */
export function fakeGmail(start: GmailConnection, overrides: Record<string, unknown> = {}) {
  let current = start;
  const log: string[] = [];
  const api = {
    get: async () => {
      log.push("get");
      return { ok: true, data: { connection: current } };
    },
    connect: async () => {
      log.push("connect");
      return { ok: true, data: { authorizationUrl: "https://accounts.google.com/o/oauth2/v2/auth?state=s1" } };
    },
    remove: async () => {
      log.push("remove");
      current = NOT_LINKED;
      return { ok: true, data: { connection: current, revokeFailed: false } };
    },
    ...overrides,
  };
  return { api: api as never, log, set: (c: GmailConnection) => (current = c) };
}

export const APPROVED_EMAIL = makeDraft("d2", { status: "approved", approvedBy: "sahip@ornek.com", approvedAt: "2026-12-09T08:42:00Z" });

export const sentDraft = (d: Draft, extra: Partial<Draft> = {}): Draft => ({
  ...d,
  sendState: "sent",
  sentBy: "ayse@ornek.com",
  sentAt: "2026-12-10T11:32:00Z",
  sentTo: "is@lavanta.com",
  sentManually: false,
  ...extra,
});

/** `send`/`markSent` for fakeOutreach: answers success unless `answer` says otherwise. */
export function sendCalls(drafts: Map<string, Draft>, log: string[], answer?: (force: boolean) => unknown) {
  return {
    send: async (_w: string, _b: string, id: string, force = false) => {
      log.push(`send ${id}${force ? " force" : ""}`);
      const custom = answer?.(force);
      if (custom) return custom;
      const d = sentDraft(drafts.get(id)!);
      drafts.set(id, d);
      return { ok: true, data: { draft: d } };
    },
    markSent: async (_w: string, _b: string, id: string) => {
      log.push(`markSent ${id}`);
      const d = sentDraft(drafts.get(id)!, { sentManually: true, sentBy: "sahip@ornek.com" });
      drafts.set(id, d);
      return { ok: true, data: { draft: d } };
    },
  };
}

export { failure };
