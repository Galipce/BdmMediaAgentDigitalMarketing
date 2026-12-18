/**
 * Spec 0018: the creator's Instagram connection and the creator analysis (ADR 0009). Never throws on HTTP
 * errors; every call returns a tagged result. Every answer is checked against the shared schema before a
 * screen sees it (a mismatch is an error, not a guess). No access information ever reaches the browser.
 * Spec 0019: a brand's collaboration proposal and the tab's brand list.
 * Spec 0020: brand discovery per category of the analysis (ADR 0012).
 * Spec 0022: the same connection is the company's Meta connection (Instagram and/or a Facebook page, any
 * kind of company); the manager's settings screen asks for the follower counts (`?counts=1`, never stored).
 */
import {
  BrandProposalResponseSchema,
  CreatorAnalysisResponseSchema,
  CreatorBrandsResponseSchema,
  DiscoveryResponseSchema,
  InstagramConnectionResponseSchema,
  InstagramConnectStartSchema,
  InstagramReturnSchema,
  type BrandProposalResponse,
  type CreatorAnalysisResponse,
  type CreatorBrandRow,
  type DiscoveryResponse,
  type InstagramConnection,
  type InstagramReturn,
} from "@bdm/shared";
import { call } from "./outreach-client";
import { rememberWorkspace, type ApiFailure, type ApiResult } from "./workspaces-client";

const igUrl = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/instagram`;
const analysisUrl = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/creator/analysis`;
const creatorBrandsUrl = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/creator/brands`;
const discoveryUrl = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/creator/discovery`;
const proposalUrl = (ws: string, brand: string) =>
  `/api/workspaces/${encodeURIComponent(ws)}/brands/${encodeURIComponent(brand)}/proposal`;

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
  get: (ws: string, opts: { counts?: boolean } = {}) =>
    checked(call(opts.counts ? `${igUrl(ws)}?counts=1` : igUrl(ws)), InstagramConnectionResponseSchema),
  connect: (ws: string) => checked(call(`${igUrl(ws)}/connect`, post), InstagramConnectStartSchema),
  remove: (ws: string) => checked(call(igUrl(ws), { method: "DELETE" }), InstagramConnectionResponseSchema),
};

export const creatorApi = {
  get: (ws: string) => checked(call(analysisUrl(ws)), CreatorAnalysisResponseSchema),
  /** R-6: an editor's or manager's request; may take up to 90 seconds */
  start: (ws: string) => checked(call(analysisUrl(ws), post), CreatorAnalysisResponseSchema),
  /** spec 0019: the brands with their proposal state, for the tab */
  brands: (ws: string) => checked(call(creatorBrandsUrl(ws)), CreatorBrandsResponseSchema),
};

export const proposalApi = {
  get: (ws: string, brand: string) => checked(call(proposalUrl(ws, brand)), BrandProposalResponseSchema),
  /** R-8: an editor's or manager's request; may take up to 60 seconds */
  prepare: (ws: string, brand: string) => checked(call(proposalUrl(ws, brand), post), BrandProposalResponseSchema),
};

export const discoveryApi = {
  get: (ws: string) => checked(call(discoveryUrl(ws)), DiscoveryResponseSchema),
  /** R-4: an editor's or manager's request for one category; may take up to 90 seconds */
  search: (ws: string, category: string) =>
    checked(call(discoveryUrl(ws), { method: "POST", body: JSON.stringify({ category }) }), DiscoveryResponseSchema),
};

export type InstagramApi = typeof instagramApi;
export type DiscoveryApi = typeof discoveryApi;
export type CreatorApi = typeof creatorApi;
export type ProposalApi = typeof proposalApi;
export type { BrandProposalResponse, CreatorAnalysisResponse, CreatorBrandRow, DiscoveryResponse, InstagramConnection };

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
 * Spec 0022: the result is shown on Ayarlar › Bağlı hesaplar.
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
