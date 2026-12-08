import React, { useCallback, useEffect, useState } from "react";
import { WORKSPACE_ROLE_LABELS, type MemberInput, type OrgMember } from "@bdm/shared";
import { fieldErrors, isDenied, workspacesApi, type WorkspacesApi } from "../../lib/workspaces-client";
import { Alert, busyButton, card, dangerButton, primaryButton, secondaryButton, ui } from "../briefs/status-badge";
import { NotFound } from "../no-access";
import { MemberForm, type MemberFailure, type MemberFieldErrors } from "./member-form";

type Api = Pick<WorkspacesApi, "orgMembers" | "addMember" | "removeMember">;

/**
 * Spec 0010 R-4 (review M-5): the owner's view of every organization member, with or without a role —
 * each member's role in every workspace, "Üye ekle" and "Organizasyondan kaldır" with a confirmation.
 * Members with no role anywhere (every 0008 account after setup, R-9) are listed here too.
 */
export function OrgMembersPanel({
  workspaces,
  api = workspacesApi,
  onChanged,
  onDenied,
}: {
  workspaces: { id: string; name: string }[];
  api?: Api;
  onChanged?: () => void;
  onDenied?: () => void;
}) {
  const [state, setState] = useState<"loading" | "ready" | "offline" | "denied">("loading");
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [rejected, setRejected] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [failure, setFailure] = useState<MemberFailure | undefined>();
  const [confirm, setConfirm] = useState<{ id: string; email: string } | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    const res = await api.orgMembers();
    if (!res.ok) {
      if (isDenied(res)) {
        onDenied?.();
        return setState("denied");
      }
      return setState("offline");
    }
    setMembers(res.data.members);
    setState("ready");
  }, [api, onDenied]);

  useEffect(() => {
    void load();
  }, [load]);

  const add = async (input: MemberInput) => {
    if (busy) return;
    setBusy("add-member");
    const res = await api.addMember(input);
    setBusy(null);
    if (res.ok) {
      setAdding(false);
      onChanged?.();
      return load();
    }
    if (res.code === "OWNER_ONLY") {
      // no longer the owner (review round 2 I-B): the same "not found" as loading and removing
      setAdding(false);
      onDenied?.();
      return setState("denied");
    }
    // spec 0011 CB-4: every refusal ends in the form's summary; the input stays
    if (res.code === "EMAIL_TAKEN") return setFailure({ fields: { email: res.message }, emailTaken: true });
    if (res.code === "VALIDATION_FAILED") return setFailure({ fields: fieldErrors(res) as MemberFieldErrors });
    setFailure({ message: res.message });
  };

  const remove = async (id: string) => {
    if (busy) return;
    setBusy("remove");
    setRejected(null);
    const res = await api.removeMember(id);
    setBusy(null);
    if (!res.ok) {
      // no longer the owner: not found; any other refusal (e.g. OWNER_PROTECTED) is a rejected action
      if (res.code === "OWNER_ONLY") {
        onDenied?.();
        return setState("denied");
      }
      return setRejected(res.message);
    }
    setConfirm(null);
    onChanged?.();
    await load();
  };

  if (state === "denied") return <NotFound />;

  if (adding) {
    return (
      <MemberForm
        workspaces={workspaces}
        submitting={busy === "add-member"}
        failure={failure}
        onSubmit={add}
        onCancel={() => setAdding(false)}
      />
    );
  }

  const names = new Map(workspaces.map((w) => [w.id, w.name]));
  const rolesText = (m: OrgMember) =>
    m.workspaces.length === 0
      ? "Hiçbir şirkette rolü yok"
      : m.workspaces
          .map((w) => `${names.get(w.workspaceId) ?? "Bilinmeyen şirket"}: ${WORKSPACE_ROLE_LABELS[w.role]}`)
          .join(" · ");

  return (
    <section aria-labelledby="om-title" data-testid="org-members-panel" style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 id="om-title" style={{ margin: 0, fontSize: 20 }}>Organizasyon üyeleri</h2>
        {state === "ready" && (
          <button type="button" style={primaryButton} onClick={() => { setFailure(undefined); setAdding(true); }}>
            Üye ekle
          </button>
        )}
      </div>
      {state === "loading" && <p role="status" data-testid="org-members-loading" style={{ color: ui.muted }}>Üyeler yükleniyor…</p>}
      {state === "offline" && (
        <Alert tone="error" title="Sunucuya ulaşılamıyor" action={<button type="button" style={secondaryButton} onClick={() => void load()}>Tekrar dene</button>}>
          Üyeler yüklenemedi. Bağlantınızı kontrol edip tekrar deneyin.
        </Alert>
      )}
      {rejected && <Alert tone="error" title="İşlem reddedildi">{rejected}</Alert>}
      {state === "ready" && members.length === 1 && (
        <p data-testid="org-members-only-owner" style={{ margin: 0, color: ui.muted }}>
          Organizasyonda şu an yalnızca sen varsın. Ekibini eklemek için “Üye ekle”yi kullan.
        </p>
      )}
      {state === "ready" && (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 12 }}>
          {members.map((m) => (
            <li key={m.id} data-testid="org-member" style={{ ...card, padding: 18, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div style={{ display: "grid", gap: 4 }}>
                <span style={{ fontWeight: 600 }}>{m.email}</span>
                <span style={{ fontSize: 14, color: ui.muted }}>
                  {m.isOwner ? "Organizasyon sahibi · Her şirkette Yönetici" : rolesText(m)}
                  {m.mustChangePassword ? " · İlk girişini bekliyor" : ""}
                </span>
              </div>
              {!m.isOwner && (
                <button type="button" style={dangerButton} aria-label={`${m.email} üyesini organizasyondan kaldır`}
                  onClick={() => setConfirm({ id: m.id, email: m.email })}>
                  Organizasyondan kaldır
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {confirm && (
        <div role="alertdialog" aria-labelledby="omr-title" aria-describedby="omr-desc" data-testid="org-remove-confirm" style={{ ...card, display: "grid", gap: 12, borderColor: ui.errorBd }}>
          <h3 id="omr-title" style={{ margin: 0, fontSize: 18 }}>{confirm.email} organizasyondan kaldırılsın mı?</h3>
          <p id="omr-desc" style={{ margin: 0, color: ui.muted }}>Açık oturumları hemen kapanır, tüm şirketlerdeki rolleri silinir ve tekrar giriş yapamaz.</p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <button type="button" aria-disabled={busy !== null} style={busy === "remove" ? busyButton : dangerButton}
              onClick={() => void remove(confirm.id)}>
              {busy === "remove" ? "Kaldırılıyor…" : "Evet, kaldır"}
            </button>
            <button type="button" style={secondaryButton} onClick={() => setConfirm(null)}>Vazgeç</button>
          </div>
        </div>
      )}
    </section>
  );
}
