import React, { useEffect, useState } from "react";
import { WORKSPACE_LIMITS, WORKSPACE_ROLE_LABELS, type MemberInput, type WorkspaceRole } from "@bdm/shared";
import { busyButton, card, inputStyle, primaryButton, secondaryButton, ui } from "../briefs/status-badge";

export type MemberFieldErrors = Partial<Record<"email" | "temporaryPassword" | "workspaces", string>>;
/** What the server said about the last attempt: field errors, the e-mail is taken, or any other refusal
 * (offline included) as its message. A new object per response; the form shows it until the next submit. */
export type MemberFailure = { fields?: MemberFieldErrors; emailTaken?: boolean; message?: string };
export type MemberRoles = Record<string, WorkspaceRole | "">;

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
/** Spec 0011 CB-1: Erişim yok · İzleyici · Editör · Yönetici. */
const ROLE_ORDER: WorkspaceRole[] = ["viewer", "editor", "manager"];
/** The order fields are checked, counted and focused in (CB-4). */
const FIELD_ORDER = ["email", "temporaryPassword", "workspaces"] as const;

export function checkMemberForm(
  v: { email: string; password: string; roles: MemberRoles },
  workspaces: { id: string }[],
) {
  const errors: MemberFieldErrors = {};
  const email = v.email.trim().toLowerCase();
  if (email.length > 254 || !EMAIL.test(email)) errors.email = "Geçerli bir e-posta adresi girin.";
  if (v.password.length < WORKSPACE_LIMITS.passwordMin) {
    errors.temporaryPassword = `Parola en az 10 karakter olmalı (şu an ${v.password.length}).`;
  } else if (v.password.length > WORKSPACE_LIMITS.passwordMax) {
    errors.temporaryPassword = "Parola en fazla 128 karakter olmalı.";
  }
  // CB-2: only the workspaces given a role, in the given order; none chosen → no `workspaces` key (0010)
  const grants = workspaces.flatMap((w) => {
    const role = v.roles[w.id];
    return role ? [{ workspaceId: w.id, role }] : [];
  });
  const input: MemberInput | undefined =
    Object.keys(errors).length === 0
      ? { email, temporaryPassword: v.password, ...(grants.length ? { workspaces: grants } : {}) }
      : undefined;
  return { input, errors };
}

/** Spec 0010 R-4, spec 0011: the owner opens an account with a temporary password and, optionally, a
 * role in each workspace of the organization. */
export function MemberForm({
  workspaces,
  submitting = false,
  failure,
  onSubmit,
  onCancel,
}: {
  /** Every workspace of the organization, in the workspace switcher's order (CB-1); none → CB-3. */
  workspaces: { id: string; name: string }[];
  submitting?: boolean;
  failure?: MemberFailure;
  onSubmit: (input: MemberInput) => void;
  onCancel: () => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [roles, setRoles] = useState<MemberRoles>({});
  const [local, setLocal] = useState<MemberFieldErrors>({});
  const [server, setServer] = useState<MemberFailure | undefined>(failure);

  const firstRoleId = workspaces[0] ? `mf-role-${workspaces[0].id}` : undefined;
  const fieldId = { email: "mf-email", temporaryPassword: "mf-pass", workspaces: firstRoleId } as const;
  const focusFirst = (errs: MemberFieldErrors) => {
    const first = FIELD_ORDER.find((f) => errs[f]);
    const id = first ? fieldId[first] : undefined;
    if (id) document.getElementById(id)?.focus();
  };

  // a new server answer replaces the last one; on a field error the focus goes to the first bad field
  useEffect(() => {
    setServer(failure);
    if (failure?.fields) focusFirst(failure.fields);
  }, [failure]); // only a new answer: focusFirst is rebuilt every render

  const shown: MemberFieldErrors = { ...local, ...server?.fields };
  const count = FIELD_ORDER.filter((f) => shown[f]).length;
  const summary = server?.emailTaken
    ? "Üye eklenmedi: bu e-postayla bir hesap zaten var."
    : count > 0
      ? `Üye eklenmedi: ${count} alanı düzeltin.`
      : server?.message
        ? `Üye eklenmedi: ${server.message}`
        : null;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const { input, errors: found } = checkMemberForm({ email, password, roles }, workspaces);
    setLocal(found);
    setServer(undefined);
    if (!input) {
      focusFirst(found);
      return;
    }
    onSubmit(input);
  };

  const err = (id: string, msg?: string) => (msg ? <span id={`${id}-err`} style={{ fontSize: 13, color: ui.errorFg }}>{msg}</span> : null);
  return (
    <form noValidate onSubmit={submit} aria-labelledby="mf-title" aria-busy={submitting || undefined} data-testid="member-form"
      style={{ ...card, display: "grid", gap: 18, maxWidth: 560 }}>
      <h2 id="mf-title" style={{ margin: 0, fontSize: 20 }}>Üye ekle</h2>
      <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>
        Üye ilk girişte geçici şifreyle girer ve kendi şifresini belirler. Geçici şifreyi üyeye kendin ilet.
      </p>
      <div role="alert" data-testid="member-form-summary">
        {summary && (
          <div style={{ padding: "14px 16px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>
            {summary}
          </div>
        )}
      </div>
      <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="mf-email" style={{ fontSize: 14, fontWeight: 600 }}>E-posta</label>
        <input id="mf-email" type="email" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} disabled={submitting}
          aria-invalid={shown.email ? true : undefined} aria-describedby={shown.email ? "mf-email-err" : undefined}
          style={inputStyle(Boolean(shown.email))} />
        {err("mf-email", shown.email)}
      </div>
      <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="mf-pass" style={{ fontSize: 14, fontWeight: 600 }}>Geçici şifre</label>
        <input id="mf-pass" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} disabled={submitting}
          aria-invalid={shown.temporaryPassword ? true : undefined} aria-describedby={shown.temporaryPassword ? "mf-pass-err" : "mf-pass-hint"}
          style={inputStyle(Boolean(shown.temporaryPassword))} />
        {shown.temporaryPassword ? err("mf-pass", shown.temporaryPassword) : <span id="mf-pass-hint" style={{ fontSize: 13, color: ui.muted }}>10 ile 128 karakter arası.</span>}
      </div>
      {workspaces.length === 0 ? (
        <p data-testid="member-form-no-workspaces" style={{ margin: 0, color: ui.muted, fontSize: 14 }}>
          Henüz şirket yok; roller şirket oluşturulunca verilebilir.
        </p>
      ) : (
        <fieldset style={{ margin: 0, padding: 0, border: "none", display: "grid", gap: 12, minWidth: 0 }}>
          <legend style={{ padding: 0, marginBottom: 4, fontSize: 14, fontWeight: 600 }}>
            Şirket rolleri <span style={{ fontWeight: 400, color: ui.muted }}>(isteğe bağlı, sonra da verilebilir)</span>
          </legend>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 240px), 1fr))", gap: 12 }}>
            {workspaces.map((w) => {
              const id = `mf-role-${w.id}`;
              return (
                <div key={w.id} style={{ display: "grid", gap: 6, minWidth: 0 }}>
                  <label htmlFor={id} style={{ fontSize: 14, color: "#D1D5DB" }}>{w.name}</label>
                  <select id={id} value={roles[w.id] ?? ""} disabled={submitting}
                    onChange={(e) => { const r = e.target.value as WorkspaceRole | ""; setRoles((prev) => ({ ...prev, [w.id]: r })); }}
                    aria-invalid={shown.workspaces ? true : undefined} aria-describedby={shown.workspaces ? "mf-roles-err" : undefined}
                    style={{ ...inputStyle(Boolean(shown.workspaces)), width: "100%" }}>
                    <option value="">Erişim yok</option>
                    {ROLE_ORDER.map((r) => <option key={r} value={r}>{WORKSPACE_ROLE_LABELS[r]}</option>)}
                  </select>
                </div>
              );
            })}
          </div>
          {err("mf-roles", shown.workspaces)}
        </fieldset>
      )}
      <div data-testid="member-form-info" style={{ padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.5 }}>
        Geçici parolayı kişiye güvenli bir yoldan kendiniz iletin. Kaydettikten sonra hiçbir ekranda tekrar gösterilmez.
      </div>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <button type="submit" aria-disabled={submitting} style={submitting ? busyButton : primaryButton}>
          {submitting ? "Ekleniyor…" : "Üyeyi ekle"}
        </button>
        <button type="button" onClick={onCancel} disabled={submitting} style={secondaryButton}>Vazgeç</button>
      </div>
    </form>
  );
}
