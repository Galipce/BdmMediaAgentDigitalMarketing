import React, { useState } from "react";
import { WORKSPACE_LIMITS } from "@bdm/shared";
import { workspacesApi, type WorkspacesApi } from "../lib/workspaces-client";
import { Alert, BriefsStyles, busyButton, card, inputStyle, primaryButton, ui } from "./briefs/status-badge";

type Errors = { newPassword?: string; repeat?: string };

/** Spec 0010 R-4: the first sign-in sets the member's own password before anything else. */
export function FirstPassword({
  email,
  onDone,
  api = workspacesApi,
}: {
  email: string;
  onDone: () => void;
  api?: Pick<WorkspacesApi, "setPassword">;
}) {
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const next: Errors = {};
    if (password.length < WORKSPACE_LIMITS.passwordMin) {
      next.newPassword = `Parola en az 10 karakter olmalı (şu an ${password.length}).`;
    } else if (password.length > WORKSPACE_LIMITS.passwordMax) {
      next.newPassword = "Parola en fazla 128 karakter olmalı.";
    }
    if (!next.newPassword && repeat !== password) next.repeat = "Şifreler eşleşmiyor. Aynı şifreyi iki kez yazın.";
    setErrors(next);
    setFormError(null);
    if (next.newPassword || next.repeat) {
      document.getElementById(next.newPassword ? "fp-new" : "fp-repeat")?.focus();
      return;
    }
    setSubmitting(true);
    const res = await api.setPassword(password);
    setSubmitting(false);
    if (res.ok) return onDone();
    if (res.code === "VALIDATION_FAILED") {
      setErrors({ newPassword: res.details[0]?.message ?? res.message });
      return;
    }
    setFormError(res.message);
  };

  return (
    <main className="bdm-briefs" style={{ minHeight: "100vh", background: ui.bg, color: ui.text, display: "grid", placeItems: "center", padding: 24 }}>
      <BriefsStyles />
      <form noValidate onSubmit={submit} aria-labelledby="fp-title" style={{ ...card, width: "100%", maxWidth: 440, display: "grid", gap: 18 }}>
        <div style={{ display: "grid", gap: 6 }}>
          <h1 id="fp-title" style={{ margin: 0, fontSize: 24 }}>Şifreni belirle</h1>
          <p style={{ margin: 0, color: ui.muted, fontSize: 15 }}>
            {email} hesabı geçici bir şifreyle açıldı. Devam etmek için kendi şifreni belirle.
          </p>
        </div>
        {formError && <Alert tone="error" title="Şifre kaydedilemedi">{formError}</Alert>}
        <Field id="fp-new" label="Yeni şifre" hint="10 ile 128 karakter arası." value={password} onChange={setPassword} error={errors.newPassword} />
        <Field id="fp-repeat" label="Yeni şifre (tekrar)" value={repeat} onChange={setRepeat} error={errors.repeat} />
        <button type="submit" aria-disabled={submitting} style={submitting ? busyButton : primaryButton}>
          {submitting ? "Kaydediliyor…" : "Şifremi kaydet"}
        </button>
      </form>
    </main>
  );
}

function Field({
  id,
  label,
  hint,
  value,
  onChange,
  error,
}: {
  id: string;
  label: string;
  hint?: string;
  value: string;
  onChange: (v: string) => void;
  error?: string;
}) {
  const describedBy = [hint ? `${id}-hint` : "", error ? `${id}-err` : ""].filter(Boolean).join(" ") || undefined;
  return (
    <div style={{ display: "grid", gap: 6 }}>
      <label htmlFor={id} style={{ fontSize: 14, fontWeight: 600 }}>{label}</label>
      {hint && <span id={`${id}-hint`} style={{ fontSize: 13, color: ui.muted }}>{hint}</span>}
      <input
        id={id}
        type="password"
        autoComplete="new-password"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        style={inputStyle(Boolean(error))}
      />
      {error && <span id={`${id}-err`} style={{ fontSize: 13, color: ui.errorFg }}>{error}</span>}
    </div>
  );
}
