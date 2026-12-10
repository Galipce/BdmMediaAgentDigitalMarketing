/**
 * Brands client (spec 0012), the workspaces-client shape: never throws on HTTP errors, every call
 * returns a tagged result the brand screens turn into a state.
 */
import type {
  BrandDetailResponse,
  BrandEdit,
  BrandInput,
  BrandListResponse,
  BrandStage,
} from "@bdm/shared";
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

/** A rejection detail; BRAND_TAKEN and BRAND_STAGE_CHANGED carry extra keys (the clashing brand, the
 * current stage). */
export type BrandDetailItem = {
  field: string;
  code: string;
  message: string;
  brandId?: string;
  brandName?: string;
  currentStage?: BrandStage;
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

export const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

const base = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/brands`;
const one = (ws: string, id: string) => `${base(ws)}/${encodeURIComponent(id)}`;

export const brandsApi = {
  list: (ws: string) => call<BrandListResponse>(base(ws)),
  create: (ws: string, input: BrandInput) => call<BrandDetailResponse>(base(ws), json("POST", input)),
  get: (ws: string, id: string) => call<BrandDetailResponse>(one(ws, id)),
  edit: (ws: string, id: string, input: BrandEdit) => call<BrandDetailResponse>(one(ws, id), json("PATCH", input)),
  stage: (ws: string, id: string, to: BrandStage, expectedStage: BrandStage) =>
    call<BrandDetailResponse>(`${one(ws, id)}/stage`, json("POST", { to, expectedStage })),
  remove: (ws: string, id: string) => call<null>(one(ws, id), json("DELETE")),
};

export type BrandsApi = typeof brandsApi;

const DATE = new Intl.DateTimeFormat("tr-TR", { timeZone: "Europe/Istanbul", day: "numeric", month: "short", year: "numeric" });
const DATE_TIME = new Intl.DateTimeFormat("tr-TR", {
  timeZone: "Europe/Istanbul",
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** Turkey time, as the panel shows it (spec 0012 constraints). */
export const formatDate = (iso: string) => DATE.format(new Date(iso));
export const formatDateTime = (iso: string) => DATE_TIME.format(new Date(iso));

/** Case- and Turkish-letter-insensitive search key (AC-10), the server's `name_key` rule: every form of
 * i (İ I ı i) is folded to one letter first — `toLocaleLowerCase("tr")` alone turns "I" into "ı", so
 * "ikea" would miss "IKEA" (review round 1 M-1). */
export const searchKey = (s: string) =>
  s.trim().replace(/^@/, "").replace(/[İIı]/g, "i").toLocaleLowerCase("tr");
