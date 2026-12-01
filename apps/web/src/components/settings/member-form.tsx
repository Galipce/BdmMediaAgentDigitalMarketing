import React, { useState } from "react";
import { WORKSPACE_LIMITS, WORKSPACE_ROLE_LABELS, type MemberInput, type WorkspaceRole } from "@bdm/shared";
import { Alert, busyButton, card, inputStyle, primaryButton, secondaryButton, ui } from "../briefs/status-badge";

export type MemberFieldErrors = Partial<Record<"email" | "temporaryPassword" | "workspaces", string>>;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function checkMemberForm(v: { email: string; password: string; role: WorkspaceRole | "" }, workspaceId: string) {
  const errors: MemberFieldErrors = {};
  const email = v.email.trim().toLowerCase();
  if (email.length > 254 || !EMAIL.test(email)) errors.email = "Geçerli bir e-posta adresi girin.";
  if (v.password.length < WORKSPACE_LIMITS.passwordMin) {
    errors.temporaryPassword = `Parola en az 10 karakter olmalı (şu an ${v.password.length}).`;
  } else if (v.password.length > WORKSPACE_LIMITS.passwordMax) {
    errors.temporaryPassword = "Parola en fazla 128 karakter olmalı.";
  }
  const input: MemberInput | undefined =
    Object.keys(errors).length === 0
      ? { email, temporaryPassword: v.password, ...(v.role ? { workspaces: [{ workspaceId, role: v.role }] } : {}) }
      : undefined;
  return { input, errors };
}

/** Spec 0010 R-4: the owner opens an account with a temporary password. */
export function MemberForm({
  workspaceId,
  workspaceName,
  submitting = false,
  errors = {},
  formError,
  onSubmit,
  onCancel,
}: {
  /** The workspace the new member may get a role in; without it (organization view) no role is asked. */
  workspaceId?: string;
  workspaceName?: string;
  submitting?: boolean;
  errors?: MemberFieldErrors;
  formError?: string;
  onSubmit: (input: MemberInput) => void;
  onCancel: () => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<WorkspaceRole | "">("");
  const [local, setLocal] = useState<MemberFieldErrors>({});
  const shown = { ...local, ...errors };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const { input, errors: found } = checkMemberForm({ email, password, role: workspaceId ? role : "" }, workspaceId ?? "");
    setLocal(found);
    if (!input) {
      document.getElementById(found.email ? "mf-email" : "mf-pass")?.focus();
      return;
    }
    onSubmit(input);
  };

  const err = (id: string, msg?: string) => (msg ? <span id={`${id}-err`} style={{ fontSize: 13, color: ui.errorFg }}>{msg}</span> : null);
  return (
    <form noValidate onSubmit={submit} aria-labelledby="mf-title" data-testid="member-form" style={{ ...card, display: "grid", gap: 18, maxWidth: 560 }}>
      <h2 id="mf-title" style={{ margin: 0, fontSize: 20 }}>Üye ekle</h2>
      <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>
        Üye ilk girişte geçici şifreyle girer ve kendi şifresini belirler. Geçici şifreyi üyeye kendin ilet.
      </p>
      {formError && <Alert tone="error" title="Üye eklenemedi">{formError}</Alert>}
      <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="mf-email" style={{ fontSize: 14, fontWeight: 600 }}>E-posta</label>
        <input id="mf-email" type="email" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)}
          aria-invalid={shown.email ? true : undefined} aria-describedby={shown.email ? "mf-email-err" : undefined}
          style={inputStyle(Boolean(shown.email))} />
        {err("mf-email", shown.email)}
      </div>
      <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="mf-pass" style={{ fontSize: 14, fontWeight: 600 }}>Geçici şifre</label>
        <input id="mf-pass" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)}
          aria-invalid={shown.temporaryPassword ? true : undefined} aria-describedby={shown.temporaryPassword ? "mf-pass-err" : "mf-pass-hint"}
          style={inputStyle(Boolean(shown.temporaryPassword))} />
        {shown.temporaryPassword ? err("mf-pass", shown.temporaryPassword) : <span id="mf-pass-hint" style={{ fontSize: 13, color: ui.muted }}>10 ile 128 karakter arası.</span>}
      </div>
      {workspaceId && <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="mf-role" style={{ fontSize: 14, fontWeight: 600 }}>{workspaceName} şirketindeki rolü</label>
        <select id="mf-role" value={role} onChange={(e) => setRole(e.target.value as WorkspaceRole | "")}
          aria-describedby={shown.workspaces ? "mf-role-err" : undefined} style={inputStyle(Boolean(shown.workspaces))}>
          <option value="">Bu şirkette rol yok</option>
          {(Object.keys(WORKSPACE_ROLE_LABELS) as WorkspaceRole[]).map((r) => (
            <option key={r} value={r}>{WORKSPACE_ROLE_LABELS[r]}</option>
          ))}
        </select>
        {err("mf-role", shown.workspaces)}
      </div>}
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <button type="submit" aria-disabled={submitting} style={submitting ? busyButton : primaryButton}>
          {submitting ? "Ekleniyor…" : "Üyeyi ekle"}
        </button>
        <button type="button" onClick={onCancel} style={secondaryButton}>Vazgeç</button>
      </div>
    </form>
  );
}
