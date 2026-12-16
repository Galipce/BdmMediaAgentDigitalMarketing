/**
 * Spec 0018: the creator's Instagram connection and the creator analysis (ADR 0009). Never throws on HTTP
 * errors; every call returns a tagged result. Every answer is checked against the shared schema before a
 * screen sees it (a mismatch is an error, not a guess). No access information ever reaches the browser.
 */
import {
  CreatorAnalysisResponseSchema,
  InstagramConnectionResponseSchema,
  InstagramConnectStartSchema,
  InstagramReturnSchema,
  type CreatorAnalysisResponse,
  type InstagramConnection,
  type InstagramReturn,
} from "@bdm/shared";
import { call } from "./outreach-client";
import { rememberWorkspace, type ApiFailure, type ApiResult } from "./workspaces-client";

const igUrl = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/instagram`;
const analysisUrl = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/creator/analysis`;

const BAD_ANSWER: ApiFailure = {
  ok: false,
  status: 0,
  offline: false,
  code: "BAD_RESPONSE",
  message: "Sunucudan beklenmeyen bir yanıt geldi. Lütfen tekrar deneyin.",
  details: [],
};

type Schema<T> = { safeParse: (value: unknown) => { success: true; data: T } | { success: false } };

async function checked<T>(result: Promise<ApiResult<unknown>>, schema: Schema<T>): Promise<ApiResult<T>> {
  const res = await result;
  if (!res.ok) return res;
  const parsed = schema.safeParse(res.data);
  return parsed.success ? { ok: true, data: parsed.data } : BAD_ANSWER;
}

const post = { method: "POST", body: JSON.stringify({}) };

export const instagramApi = {
  get: (ws: string) => checked(call(igUrl(ws)), InstagramConnectionResponseSchema),
  connect: (ws: string) => checked(call(`${igUrl(ws)}/connect`, post), InstagramConnectStartSchema),
  remove: (ws: string) => checked(call(igUrl(ws), { method: "DELETE" }), InstagramConnectionResponseSchema),
};

export const creatorApi = {
  get: (ws: string) => checked(call(analysisUrl(ws)), CreatorAnalysisResponseSchema),
  /** R-6: an editor's or manager's request; may take up to 90 seconds */
  start: (ws: string) => checked(call(analysisUrl(ws), post), CreatorAnalysisResponseSchema),
};

export type InstagramApi = typeof instagramApi;
export type CreatorApi = typeof creatorApi;
export type { CreatorAnalysisResponse, InstagramConnection };

/** Only Meta's own consent page is a place to go (defence in depth, as 0014 I-6). Revision 2 / ADR 0011:
    the Unified Login dialog on www.facebook.com; the old Instagram Login address is refused. */
export const META_CONSENT_PREFIX = "https://www.facebook.com/dialog/oauth?";
export function isInstagramConsentUrl(url: string): boolean {
  return url.startsWith(META_CONSENT_PREFIX);
}

/** Instagram's consent page: a full-page move (the callback comes back to this origin). */
export function goToInstagram(authorizationUrl: string): void {
  window.location.assign(authorizationUrl);
}

/**
 * The panel was opened by the callback (`/?instagram=connected&workspace=…`, AC-1): remember that
 * workspace, drop the query from the address bar and say what happened. Null when not a return.
 */
export function takeInstagramReturn(): InstagramReturn | null {
  if (typeof window === "undefined") return null;
  const params = new URLSearchParams(window.location.search);
  const parsed = InstagramReturnSchema.safeParse(params.get("instagram"));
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
