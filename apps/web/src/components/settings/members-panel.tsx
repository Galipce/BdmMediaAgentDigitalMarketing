import React, { useCallback, useEffect, useState } from "react";
import {
  WORKSPACE_ROLE_LABELS,
  type MemberInput,
  type Workspace,
  type WorkspaceMembersResponse,
  type WorkspaceRole,
} from "@bdm/shared";
import { fieldErrors, isDenied, workspacesApi, type ApiResult, type WorkspacesApi } from "../../lib/workspaces-client";
import { Alert, busyButton, card, dangerButton, inputStyle, primaryButton, secondaryButton, ui } from "../briefs/status-badge";
import { NotFound } from "../no-access";
import { MemberForm, type MemberFailure, type MemberFieldErrors } from "./member-form";

const ROLES = Object.keys(WORKSPACE_ROLE_LABELS) as WorkspaceRole[];
type Api = Pick<WorkspacesApi, "members" | "setRole" | "removeFromWorkspace" | "addMember" | "removeMember">;

/**
 * Spec 0010 R-5: the members of the selected workspace. A Yönetici (and the owner, always Yönetici)
 * adds organization members with a role, changes roles and removes them from the workspace; only the
 * owner opens accounts and removes members from the organization (with a confirmation).
 */
export function MembersPanel({
  workspace,
  workspaces,
  isOwner,
  api = workspacesApi,
  onDenied,
  onOrgChanged,
}: {
  workspace: Workspace;
  /** Every workspace of the organization for the member form (spec 0011 CB-1); the page passes them.
   * Without it the form knows only this workspace. */
  workspaces?: { id: string; name: string }[];
  isOwner: boolean;
  api?: Api;
  /** The role was lowered or removed since the page loaded: the page re-reads /api/me (review M-6). */
  onDenied?: () => void;
  /** Any successful change made here — a member joined or left the organization, or a role was given,
   * changed or taken away: the organization view, which shows every member's roles, reloads
   * (review round 2 L-E, round 3 L-2). */
  onOrgChanged?: () => void;
}) {
  const [state, setState] = useState<"loading" | "ready" | "offline" | "denied">("loading");
  const [data, setData] = useState<WorkspaceMembersResponse>({ members: [], candidates: [] });
  const [busy, setBusy] = useState<string | null>(null);
  const [rejected, setRejected] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [failure, setFailure] = useState<MemberFailure | undefined>();
  const [confirm, setConfirm] = useState<{ id: string; email: string } | null>(null);
  const [candidate, setCandidate] = useState("");
  const [candidateRole, setCandidateRole] = useState<WorkspaceRole>("editor");

  const load = useCallback(async () => {
    setState("loading");
    const res = await api.members(workspace.id);
    if (!res.ok) {
      if (isDenied(res)) {
        onDenied?.();
        return setState("denied");
      }
      return setState("offline");
    }
    setData(res.data);
    setCandidate(res.data.candidates[0]?.id ?? "");
    setState("ready");
  }, [api, workspace.id, onDenied]);

  useEffect(() => {
    void load();
  }, [load]);

  const act = async (key: string, run: () => Promise<ApiResult<unknown>>) => {
    if (busy) return;
    setBusy(key);
    setRejected(null);
    const res = await run();
    setBusy(null);
    if (!res.ok) {
      // removed from the workspace meanwhile: it now looks like "not found" (review M-6); a lowered role
      // is a rejected action (spec state "rol işlemi reddedildi"), and the page re-reads the member
      if (res.code === "WORKSPACE_NOT_FOUND") {
        onDenied?.();
        return setState("denied");
      }
      if (res.code === "ROLE_FORBIDDEN") onDenied?.();
      setRejected(res.message || "İşlem yapılamadı.");
      return;
    }
    onOrgChanged?.();
    await load();
  };

  const add = async (input: MemberInput) => {
    if (busy) return;
    setBusy("add-member");
    const res = await api.addMember(input);
    setBusy(null);
    if (res.ok) {
      setAdding(false);
      onOrgChanged?.();
      return load();
    }
    // spec 0011 CB-4: every refusal ends in the form's summary; the input stays
    if (res.code === "EMAIL_TAKEN") return setFailure({ fields: { email: res.message }, emailTaken: true });
    if (res.code === "VALIDATION_FAILED") return setFailure({ fields: fieldErrors(res) as MemberFieldErrors });
    setFailure({ message: res.message });
  };

  if (state === "denied") return <NotFound />;

  if (adding) {
    return (
      <MemberForm
        workspaces={workspaces ?? [{ id: workspace.id, name: workspace.name }]}
        submitting={busy === "add-member"}
        failure={failure}
        onSubmit={add}
        onCancel={() => setAdding(false)}
      />
    );
  }

  const onlyOwner = state === "ready" && data.members.length === 1;
  return (
    <section aria-labelledby="mp-title" data-testid="members-panel" style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 id="mp-title" style={{ margin: 0, fontSize: 20 }}>{workspace.name} üyeleri</h2>
        {isOwner && state === "ready" && (
          <button type="button" style={primaryButton} onClick={() => { setFailure(undefined); setAdding(true); }}>
            Üye ekle
          </button>
        )}
      </div>
      {state === "loading" && <p role="status" data-testid="members-loading" style={{ color: ui.muted }}>Üyeler yükleniyor…</p>}
      {state === "offline" && (
        <Alert tone="error" title="Sunucuya ulaşılamıyor" action={<button type="button" style={secondaryButton} onClick={() => void load()}>Tekrar dene</button>}>
          Üyeler yüklenemedi. Bağlantınızı kontrol edip tekrar deneyin.
        </Alert>
      )}
      {rejected && <Alert tone="error" title="İşlem reddedildi">{rejected}</Alert>}
      {onlyOwner && (
        <p data-testid="members-only-owner" style={{ margin: 0, color: ui.muted }}>
          Bu şirkette şu an yalnızca sen varsın.{isOwner ? " Ekibini eklemek için “Üye ekle”yi kullan." : ""}
        </p>
      )}
      {state === "ready" && (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 12 }}>
          {data.members.map((m) => (
            <li key={m.id} style={{ ...card, padding: 18, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div style={{ display: "grid", gap: 4 }}>
                <span style={{ fontWeight: 600 }}>{m.email}</span>
                <span style={{ fontSize: 14, color: ui.muted }}>
                  {WORKSPACE_ROLE_LABELS[m.role]}{m.isOwner ? " · Organizasyon sahibi" : ""}
                </span>
              </div>
              {!m.isOwner && (
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <label htmlFor={`role-${m.id}`} className="bdm-sr">{m.email} için rol</label>
                  <select
                    id={`role-${m.id}`}
                    value={m.role}
                    aria-disabled={busy !== null}
                    onChange={(e) => void act(`role-${m.id}`, () => api.setRole(workspace.id, m.id, e.target.value as WorkspaceRole))}
                    style={{ ...inputStyle(false), width: "auto" }}
                  >
                    {ROLES.map((r) => <option key={r} value={r}>{WORKSPACE_ROLE_LABELS[r]}</option>)}
                  </select>
                  <button type="button" aria-disabled={busy !== null} style={busy === `out-${m.id}` ? busyButton : secondaryButton}
                    aria-label={`${m.email} üyesini şirketten çıkar`}
                    onClick={() => void act(`out-${m.id}`, () => api.removeFromWorkspace(workspace.id, m.id))}>
                    {busy === `out-${m.id}` ? "Çıkarılıyor…" : "Şirketten çıkar"}
                  </button>
                  {isOwner && (
                    <button type="button" style={dangerButton} aria-label={`${m.email} üyesini organizasyondan kaldır`}
                      onClick={() => setConfirm({ id: m.id, email: m.email })}>
                      Organizasyondan kaldır
                    </button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {confirm && (
        <div role="alertdialog" aria-labelledby="rm-title" aria-describedby="rm-desc" data-testid="remove-confirm" style={{ ...card, display: "grid", gap: 12, borderColor: ui.errorBd }}>
          <h3 id="rm-title" style={{ margin: 0, fontSize: 18 }}>{confirm.email} organizasyondan kaldırılsın mı?</h3>
          <p id="rm-desc" style={{ margin: 0, color: ui.muted }}>Açık oturumları hemen kapanır, tüm şirketlerdeki rolleri silinir ve tekrar giriş yapamaz.</p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <button type="button" aria-disabled={busy !== null} style={busy === "remove" ? busyButton : dangerButton}
              onClick={() => void act("remove", async () => { const r = await api.removeMember(confirm.id); if (r.ok) setConfirm(null); return r; })}>
              {busy === "remove" ? "Kaldırılıyor…" : "Evet, kaldır"}
            </button>
            <button type="button" style={secondaryButton} onClick={() => setConfirm(null)}>Vazgeç</button>
          </div>
        </div>
      )}
      {state === "ready" && data.candidates.length > 0 && (
        <form
          aria-labelledby="ac-title"
          onSubmit={(e) => { e.preventDefault(); if (candidate) void act("add", () => api.setRole(workspace.id, candidate, candidateRole)); }}
          style={{ ...card, display: "grid", gap: 12 }}
        >
          <h3 id="ac-title" style={{ margin: 0, fontSize: 18 }}>Organizasyondan üye ekle</h3>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "end" }}>
            <div style={{ display: "grid", gap: 6 }}>
              <label htmlFor="ac-member" style={{ fontSize: 14, fontWeight: 600 }}>Üye</label>
              <select id="ac-member" value={candidate} onChange={(e) => setCandidate(e.target.value)} style={{ ...inputStyle(false), width: "auto" }}>
                {data.candidates.map((c) => <option key={c.id} value={c.id}>{c.email}</option>)}
              </select>
            </div>
            <div style={{ display: "grid", gap: 6 }}>
              <label htmlFor="ac-role" style={{ fontSize: 14, fontWeight: 600 }}>Rol</label>
              <select id="ac-role" value={candidateRole} onChange={(e) => setCandidateRole(e.target.value as WorkspaceRole)} style={{ ...inputStyle(false), width: "auto" }}>
                {ROLES.map((r) => <option key={r} value={r}>{WORKSPACE_ROLE_LABELS[r]}</option>)}
              </select>
            </div>
            <button type="submit" aria-disabled={busy !== null} style={busy === "add" ? busyButton : primaryButton}>
              {busy === "add" ? "Ekleniyor…" : "Şirkete ekle"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
