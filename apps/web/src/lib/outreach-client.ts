/**
 * Outreach drafts client (spec 0013), the brands-client shape: never throws on HTTP errors; every call
 * returns a tagged result the draft screens turn into a state. The text of a draft is never logged.
 */
import type { DraftGenerateInput, DraftListResponse, DraftResponse, ReplyDraftInput, ReplyDraftResponse } from "@bdm/shared";
import { fetchWithSession } from "./session-client";
import type { ApiFailure, ApiResult } from "./workspaces-client";

const OFFLINE: ApiFailure = {
  ok: false,
  status: 0,
  offline: true,
  code: "OFFLINE",
  message: "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin.",
  details: [],
};

export async function call<T>(url: string, init?: RequestInit): Promise<ApiResult<T>> {
  let res: Response;
  try {
    res = await fetchWithSession(url, {
      ...init,
      headers: init?.body ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    return OFFLINE;
  }
  let body: unknown = null;
  try {
    body = res.status === 204 ? null : await res.json();
  } catch {
    body = null;
  }
  if (res.ok) return { ok: true, data: body as T };
  const err = (body as { error?: ApiFailure } | null)?.error;
  if (!err || typeof err.code !== "string") return { ...OFFLINE, status: res.status };
  return {
    ok: false,
    status: res.status,
    offline: false,
    code: err.code,
    message: err.message,
    details: Array.isArray(err.details) ? err.details : [],
  };
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

const base = (ws: string, brand: string) =>
  `/api/workspaces/${encodeURIComponent(ws)}/brands/${encodeURIComponent(brand)}/drafts`;
const one = (ws: string, brand: string, id: string) => `${base(ws, brand)}/${encodeURIComponent(id)}`;

export const outreachApi = {
  list: (ws: string, brand: string) => call<DraftListResponse>(base(ws, brand)),
  generate: (ws: string, brand: string, input: DraftGenerateInput) =>
    call<DraftResponse>(base(ws, brand), json("POST", input)),
  get: (ws: string, brand: string, id: string) => call<DraftResponse>(one(ws, brand, id)),
  edit: (ws: string, brand: string, id: string, input: { subject?: string; body?: string }) =>
    call<DraftResponse>(one(ws, brand, id), json("PATCH", input)),
  approve: (ws: string, brand: string, id: string, expectedVersion: number) =>
    call<DraftResponse>(`${one(ws, brand, id)}/approve`, json("POST", { expectedVersion })),
  duplicate: (ws: string, brand: string, id: string) => call<DraftResponse>(`${one(ws, brand, id)}/duplicate`, json("POST")),
  remove: (ws: string, brand: string, id: string) => call<null>(one(ws, brand, id), json("DELETE")),
  // spec 0014: send an approved e-mail from the company's Gmail; `force` only after "Yine de gönder".
  // Spec 0015: the To and CC chosen from the brand's contacts; a forced send without them goes to the
  // unknown attempt's own recipients (G-4), with them to the ones chosen again (plan A-1)
  send: (ws: string, brand: string, id: string, recipients: SendRecipients | null, force = false) =>
    call<DraftResponse>(
      `${one(ws, brand, id)}/send`,
      json("POST", { ...(recipients ? { to: recipients.to, cc: recipients.cc } : {}), ...(force ? { force: true } : {}) }),
    ),
  markSent: (ws: string, brand: string, id: string) => call<DraftResponse>(`${one(ws, brand, id)}/mark-sent`, json("POST")),
  // spec 0017: a draft answering the latest reply of this sent e-mail (read from Gmail now, ADR 0007)
  replyDraft: (ws: string, brand: string, id: string, input: ReplyDraftInput) =>
    call<ReplyDraftResponse>(`${one(ws, brand, id)}/reply-draft`, json("POST", input)),
};

export type OutreachApi = typeof outreachApi;

/** The addresses a send goes to (spec 0015 C-3). */
export type SendRecipients = { to: string[]; cc: string[] };

/** The AI-failure codes: the server saved nothing and kept the daily slot (R-9). */
export const AI_FAILURES = ["AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT"];
