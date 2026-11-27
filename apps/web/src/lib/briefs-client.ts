/**
 * Briefs client (Spec 0009). Thin wrapper over the briefs API on top of
 * fetchWithSession (401 → one refresh + one retry). Never throws on HTTP errors:
 * every call returns a tagged result the panel turns into a screen state.
 */
import type {
  Applicant,
  BriefCreateInput,
  BriefEditInput,
  BriefStatus,
  BriefView,
  MyApplication,
} from "@bdm/shared";
import { fetchWithSession } from "./session-client";

export type ApiFailure = {
  ok: false;
  status: number;
  offline: boolean;
  code: string;
  message: string;
  details: { field: string; code: string; message: string }[];
  brief?: BriefView;
};
export type ApiResult<T> = { ok: true; data: T } | ApiFailure;

const OFFLINE: ApiFailure = {
  ok: false,
  status: 0,
  offline: true,
  code: "OFFLINE",
  message: "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin.",
  details: [],
};

async function call<T>(url: string, init?: RequestInit): Promise<ApiResult<T>> {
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
    body = await res.json();
  } catch {
    body = null;
  }
  if (res.ok) return { ok: true, data: body as T };
  // A rewrite whose target is down answers 500 without our error body (docs/conventions.md).
  const err = (body as { error?: ApiFailure } | null)?.error;
  if (!err || typeof err.code !== "string") return { ...OFFLINE, status: res.status };
  return {
    ok: false,
    status: res.status,
    offline: false,
    code: err.code,
    message: err.message,
    details: Array.isArray(err.details) ? err.details : [],
    brief: (body as { brief?: BriefView }).brief,
  };
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const briefsApi = {
  list: (view?: "open" | "mine") =>
    call<{ briefs: BriefView[] }>(view ? `/api/briefs?view=${view}` : "/api/briefs"),
  get: (id: string) => call<{ brief: BriefView }>(`/api/briefs/${encodeURIComponent(id)}`),
  create: (input: BriefCreateInput) => call<{ brief: BriefView }>("/api/briefs", json("POST", input)),
  edit: (id: string, input: BriefEditInput) =>
    call<{ brief: BriefView }>(`/api/briefs/${encodeURIComponent(id)}`, json("PATCH", input)),
  transition: (
    id: string,
    to: BriefStatus,
    expectedStatus: BriefStatus,
    payload: { assignedCreatorId?: string; deliverableUrl?: string } = {}
  ) =>
    call<{ brief: BriefView }>(
      `/api/briefs/${encodeURIComponent(id)}/transitions`,
      json("POST", { to, expectedStatus, ...payload })
    ),
  apply: (id: string) => call<unknown>(`/api/briefs/${encodeURIComponent(id)}/applications`, json("POST")),
  withdraw: (id: string) =>
    call<unknown>(`/api/briefs/${encodeURIComponent(id)}/applications/me`, json("DELETE")),
  applicants: (id: string) =>
    call<{ applicants: Applicant[] }>(`/api/briefs/${encodeURIComponent(id)}/applications`),
  myApplications: () => call<{ applications: MyApplication[] }>("/api/me/applications"),
};

/** "2026-12-12T17:00" (datetime-local, viewer's zone) → "2026-12-12T17:00:00+03:00". */
export function localToOffsetIso(local: string, offsetMinutes?: number): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(local.trim());
  if (!m) return null;
  const [, y, mo, d, h, mi] = m;
  const offset =
    offsetMinutes ?? -new Date(Number(y), Number(mo) - 1, Number(d), Number(h), Number(mi)).getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const abs = Math.abs(offset);
  const oh = String(Math.floor(abs / 60)).padStart(2, "0");
  const om = String(abs % 60).padStart(2, "0");
  return `${y}-${mo}-${d}T${h}:${mi}:00${sign}${oh}:${om}`;
}

/** ISO instant → datetime-local value in the viewer's zone. */
export function isoToLocalInput(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** "18.000" · "18000" · "18.000,50" (TL) → kuruş; NaN when not a TL amount. Never floats money. */
export function tlToCents(input: string): number {
  const s = input.trim().replace(/\s|₺/g, "");
  const m = /^(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?$/.exec(s);
  if (!m) return Number.NaN;
  const lira = Number(m[1].replace(/\./g, ""));
  const kurus = m[2] ? Number(m[2].padEnd(2, "0")) : 0;
  return lira * 100 + kurus;
}

export function formatCents(cents: number): string {
  const lira = Math.trunc(cents / 100);
  const kurus = String(Math.abs(cents % 100)).padStart(2, "0");
  return `₺${lira.toLocaleString("tr-TR")},${kurus}`;
}

export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("tr-TR", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export const CATEGORY_LABELS: Record<string, string> = {
  tech: "Teknoloji",
  fashion: "Moda",
  fitness: "Fitness",
  saas: "SaaS",
  beauty: "Güzellik",
  food: "Yemek",
  lifestyle: "Yaşam tarzı",
  other: "Diğer",
};
