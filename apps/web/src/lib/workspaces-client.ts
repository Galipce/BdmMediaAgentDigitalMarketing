/**
 * Workspaces client (Spec 0010). Thin wrapper over the organization and workspace API on top of
 * fetchWithSession (401 → one refresh + one retry). Never throws on HTTP errors: every call returns a
 * tagged result the panel turns into a screen state (the 0009 briefs client's shape).
 */
import type {
  MeResponse,
  MemberInput,
  OrgMember,
  Workspace,
  WorkspaceEdit,
  WorkspaceInput,
  WorkspaceMembersResponse,
  WorkspaceRole,
} from "@bdm/shared";
import { fetchWithSession } from "./session-client";

export type ApiFailure = {
  ok: false;
  status: number;
  offline: boolean;
  code: string;
  message: string;
  details: { field: string; code: string; message: string }[];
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

const ws = (id: string) => `/api/workspaces/${encodeURIComponent(id)}`;

export const workspacesApi = {
  me: () => call<MeResponse>("/api/me"),
  setPassword: (newPassword: string) => call<null>("/api/me/password", json("POST", { newPassword })),
  list: () => call<{ workspaces: Workspace[] }>("/api/workspaces"),
  create: (input: WorkspaceInput) => call<{ workspace: Workspace }>("/api/workspaces", json("POST", input)),
  edit: (id: string, input: WorkspaceEdit) => call<{ workspace: Workspace }>(ws(id), json("PATCH", input)),
  members: (id: string) => call<WorkspaceMembersResponse>(`${ws(id)}/members`),
  setRole: (id: string, userId: string, role: WorkspaceRole) =>
    call<WorkspaceMembersResponse>(`${ws(id)}/members/${encodeURIComponent(userId)}`, json("PUT", { role })),
  removeFromWorkspace: (id: string, userId: string) =>
    call<null>(`${ws(id)}/members/${encodeURIComponent(userId)}`, json("DELETE")),
  orgMembers: () => call<{ members: OrgMember[] }>("/api/org/members"),
  addMember: (input: MemberInput) => call<{ member: OrgMember }>("/api/org/members", json("POST", input)),
  removeMember: (userId: string) => call<null>(`/api/org/members/${encodeURIComponent(userId)}`, json("DELETE")),
};

export type WorkspacesApi = typeof workspacesApi;

/* The last chosen workspace is remembered in this browser only (R-7, G-4). Storage may be missing or
   throw (a private window, blocked site data): the panel then opens the first workspace. */
const LAST_KEY = "bdm.lastWorkspace";

export function rememberWorkspace(id: string): void {
  try {
    window.localStorage.setItem(LAST_KEY, id);
  } catch {
    /* not remembered: the next visit opens the first workspace */
  }
}

export function rememberedWorkspace(): string | null {
  try {
    return window.localStorage.getItem(LAST_KEY);
  } catch {
    return null;
  }
}

/** The remembered workspace while the member can still reach it, else the first one (R-7). */
export function pickWorkspace(list: Workspace[], remembered: string | null): Workspace | null {
  if (list.length === 0) return null;
  return list.find((w) => w.id === remembered) ?? list[0];
}

/** A reply that means "you do not reach this" (a role lowered or removed since the page loaded): the
 * screen shows "not found", never the offline message (spec 0010 UX, review M-6). */
export function isDenied(failure: ApiFailure): boolean {
  return !failure.offline && (failure.status === 403 || failure.status === 404);
}

/** Field errors as the forms show them, keyed by the API's field names. */
export function fieldErrors(failure: ApiFailure): Record<string, string> {
  const out: Record<string, string> = {};
  for (const d of failure.details) {
    if (d.field && !out[d.field]) out[d.field] = d.message;
  }
  return out;
}
