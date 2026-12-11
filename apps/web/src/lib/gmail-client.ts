/**
 * Spec 0014: the company's Gmail connection (ADR 0005). Never throws on HTTP errors; every call returns
 * a tagged result. No access information ever reaches the browser: the server keeps it.
 */
import { GmailReturnSchema, type GmailConnection, type GmailReturn, type RepliesCheckResponse } from "@bdm/shared";
import { call } from "./outreach-client";
import { rememberWorkspace } from "./workspaces-client";

const url = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/gmail`;

export const gmailApi = {
  get: (ws: string) => call<{ connection: GmailConnection }>(url(ws)),
  connect: (ws: string) =>
    call<{ authorizationUrl: string }>(`${url(ws)}/connect`, { method: "POST", body: JSON.stringify({}) }),
  remove: (ws: string) =>
    call<{ connection: GmailConnection; revokeFailed: boolean }>(url(ws), { method: "DELETE" }),
  /** spec 0016 R-4: an editor's or manager's reply check; at most one a minute reaches Gmail */
  checkReplies: (ws: string) =>
    call<RepliesCheckResponse>(`${url(ws)}/replies/check`, { method: "POST", body: JSON.stringify({}) }),
};

export type GmailApi = typeof gmailApi;

/** Only Google's own consent page is a place to go (review round 1 I-6: defence in depth). */
export function isGoogleConsentUrl(url: string): boolean {
  return url.startsWith("https://accounts.google.com/");
}

/** Google's consent page: a full-page move (the callback comes back to this origin). */
export function goToGoogle(authorizationUrl: string): void {
  window.location.assign(authorizationUrl);
}

/**
 * The panel was opened by the callback (`/?gmail=connected&workspace=…`, AC-1): remember that
 * workspace, drop the query from the address bar and say what happened. Null when not a return.
 */
export function takeGmailReturn(): GmailReturn | null {
  if (typeof window === "undefined") return null;
  const params = new URLSearchParams(window.location.search);
  const parsed = GmailReturnSchema.safeParse(params.get("gmail"));
  if (!parsed.success) return null;
  const ws = params.get("workspace");
  if (ws) rememberWorkspace(ws);
  try {
    window.history.replaceState(null, "", window.location.pathname);
  } catch {
    /* the address keeps the query; harmless */
  }
  return parsed.data;
}
