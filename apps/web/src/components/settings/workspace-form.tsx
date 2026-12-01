import React, { useState } from "react";
import { WORKSPACE_KIND_LABELS, WORKSPACE_LIMITS, type Workspace, type WorkspaceInput, type WorkspaceKind } from "@bdm/shared";
import { Alert, busyButton, card, inputStyle, primaryButton, secondaryButton, ui } from "../briefs/status-badge";

export type WorkspaceFieldErrors = Partial<Record<"name" | "kind" | "description", string>>;

/** Client-side checks mirror the server rules (R-3, G-5); the server stays the authority. */
export function checkWorkspaceForm(v: { name: string; kind: WorkspaceKind | ""; description: string }) {
  const errors: WorkspaceFieldErrors = {};
  const name = v.name.trim();
  const description = v.description.trim();
  if (name.length < WORKSPACE_LIMITS.nameMin || name.length > WORKSPACE_LIMITS.nameMax) {
    errors.name = `Şirket adı 1 ile 80 karakter arasında olmalı (şu an ${name.length}).`;
  }
  if (!v.kind) errors.kind = "Şirket türünü seçin.";
  if (description.length > WORKSPACE_LIMITS.descriptionMax) {
    errors.description = `Açıklama en fazla 500 karakter olmalı (şu an ${description.length}).`;
  }
  const input: WorkspaceInput | undefined =
    Object.keys(errors).length === 0 && v.kind ? { name, kind: v.kind, description } : undefined;
  return { input, errors };
}

export function WorkspaceForm({
  initial,
  submitting = false,
  errors = {},
  formError,
  onSubmit,
  onCancel,
}: {
  initial?: Workspace;
  submitting?: boolean;
  errors?: WorkspaceFieldErrors;
  formError?: string;
  onSubmit: (input: WorkspaceInput) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [kind, setKind] = useState<WorkspaceKind | "">(initial?.kind ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [local, setLocal] = useState<WorkspaceFieldErrors>({});
  const shown = { ...local, ...errors };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const { input, errors: found } = checkWorkspaceForm({ name, kind, description });
    setLocal(found);
    if (!input) {
      const first = found.name ? "wf-name" : found.kind ? "wf-kind-creator" : "wf-desc";
      document.getElementById(first)?.focus();
      return;
    }
    onSubmit(input);
  };

  const title = initial ? `${initial.name} şirketini düzenle` : "Yeni şirket";
  return (
    <form noValidate onSubmit={submit} aria-labelledby="wf-title" data-testid="workspace-form" style={{ ...card, display: "grid", gap: 18, maxWidth: 560 }}>
      <h2 id="wf-title" tabIndex={-1} style={{ margin: 0, fontSize: 20 }}>{title}</h2>
      {formError && <Alert tone="error" title="Şirket kaydedilemedi">{formError}</Alert>}
      <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="wf-name" style={{ fontSize: 14, fontWeight: 600 }}>Şirket adı</label>
        <input
          id="wf-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          aria-invalid={shown.name ? true : undefined}
          aria-describedby={shown.name ? "wf-name-err" : undefined}
          style={inputStyle(Boolean(shown.name))}
        />
        {shown.name && <span id="wf-name-err" style={{ fontSize: 13, color: ui.errorFg }}>{shown.name}</span>}
      </div>
      <fieldset aria-describedby={shown.kind ? "wf-kind-err" : undefined} style={{ border: 0, padding: 0, margin: 0, display: "grid", gap: 8 }}>
        <legend style={{ fontSize: 14, fontWeight: 600, marginBottom: 6 }}>Tür</legend>
        {(Object.keys(WORKSPACE_KIND_LABELS) as WorkspaceKind[]).map((k) => (
          <label key={k} htmlFor={`wf-kind-${k}`} style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 44, fontSize: 15 }}>
            <input id={`wf-kind-${k}`} type="radio" name="kind" value={k} checked={kind === k} onChange={() => setKind(k)} />
            {WORKSPACE_KIND_LABELS[k]}
          </label>
        ))}
        {shown.kind && <span id="wf-kind-err" style={{ fontSize: 13, color: ui.errorFg }}>{shown.kind}</span>}
      </fieldset>
      <div style={{ display: "grid", gap: 6 }}>
        <label htmlFor="wf-desc" style={{ fontSize: 14, fontWeight: 600 }}>Kısa açıklama (isteğe bağlı)</label>
        <textarea
          id="wf-desc"
          value={description}
          rows={3}
          onChange={(e) => setDescription(e.target.value)}
          aria-invalid={shown.description ? true : undefined}
          aria-describedby={shown.description ? "wf-desc-err" : "wf-desc-hint"}
          style={{ ...inputStyle(Boolean(shown.description)), height: "auto", padding: "10px 14px" }}
        />
        {shown.description ? (
          <span id="wf-desc-err" style={{ fontSize: 13, color: ui.errorFg }}>{shown.description}</span>
        ) : (
          <span id="wf-desc-hint" style={{ fontSize: 13, color: ui.muted }}>En fazla 500 karakter.</span>
        )}
      </div>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <button type="submit" aria-disabled={submitting} style={submitting ? busyButton : primaryButton}>
          {submitting ? "Kaydediliyor…" : initial ? "Değişiklikleri kaydet" : "Şirketi oluştur"}
        </button>
        <button type="button" onClick={onCancel} style={secondaryButton}>Vazgeç</button>
      </div>
    </form>
  );
}
