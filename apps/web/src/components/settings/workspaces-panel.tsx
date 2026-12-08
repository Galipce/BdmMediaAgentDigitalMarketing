import React, { useCallback, useEffect, useState } from "react";
import { WORKSPACE_KIND_LABELS, type Workspace, type WorkspaceInput } from "@bdm/shared";
import { fieldErrors, isDenied, workspacesApi, type WorkspacesApi } from "../../lib/workspaces-client";
import { NotFound } from "../no-access";
import { Alert, card, primaryButton, secondaryButton, ui } from "../briefs/status-badge";
import { WorkspaceForm, type WorkspaceFieldErrors } from "./workspace-form";

type View = { mode: "list" } | { mode: "create" } | { mode: "edit"; workspace: Workspace };

/** Spec 0010 R-3: the owner's workspaces — list, create, edit (no delete in this work). */
export function WorkspacesPanel({
  api = workspacesApi,
  onChanged,
  onDenied,
}: {
  api?: Pick<WorkspacesApi, "list" | "create" | "edit">;
  onChanged?: (workspace?: Workspace) => void;
  /** Not the owner any more (review M-6): the page re-reads /api/me. */
  onDenied?: () => void;
}) {
  const [state, setState] = useState<"loading" | "ready" | "offline" | "denied">("loading");
  const [items, setItems] = useState<Workspace[]>([]);
  const [view, setView] = useState<View>({ mode: "list" });
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState<WorkspaceFieldErrors>({});
  const [formError, setFormError] = useState<string | undefined>();

  const load = useCallback(async () => {
    setState("loading");
    const res = await api.list();
    if (!res.ok) {
      if (isDenied(res)) {
        onDenied?.();
        return setState("denied");
      }
      return setState("offline");
    }
    setItems(res.data.workspaces);
    setState("ready");
  }, [api, onDenied]);

  useEffect(() => {
    void load();
  }, [load]);

  const open = (v: View) => {
    setErrors({});
    setFormError(undefined);
    setView(v);
  };

  const save = async (input: WorkspaceInput) => {
    if (submitting) return;
    setSubmitting(true);
    const res = view.mode === "edit" ? await api.edit(view.workspace.id, input) : await api.create(input);
    setSubmitting(false);
    if (res.ok) {
      open({ mode: "list" });
      onChanged?.(res.data.workspace);
      return load();
    }
    if (res.code === "OWNER_ONLY") {
      onDenied?.();
      return setState("denied");
    }
    if (res.code === "WORKSPACE_NAME_TAKEN") return setErrors({ name: res.message });
    if (res.code === "VALIDATION_FAILED") return setErrors(fieldErrors(res));
    setFormError(res.message);
  };

  if (state === "denied") return <NotFound />;

  if (view.mode !== "list") {
    return (
      <WorkspaceForm
        key={view.mode === "edit" ? view.workspace.id : "new"}
        initial={view.mode === "edit" ? view.workspace : undefined}
        submitting={submitting}
        errors={errors}
        formError={formError}
        onSubmit={save}
        onCancel={() => open({ mode: "list" })}
      />
    );
  }

  return (
    <section aria-labelledby="wp-title" data-testid="workspaces-panel" style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 id="wp-title" style={{ margin: 0, fontSize: 20 }}>Şirketler</h2>
        {state === "ready" && items.length > 0 && (
          <button type="button" style={primaryButton} onClick={() => open({ mode: "create" })}>Yeni şirket</button>
        )}
      </div>
      {state === "loading" && <p role="status" data-testid="workspaces-loading" style={{ color: ui.muted }}>Şirketler yükleniyor…</p>}
      {state === "offline" && (
        <Alert tone="error" title="Sunucuya ulaşılamıyor" action={<button type="button" style={secondaryButton} onClick={() => void load()}>Tekrar dene</button>}>
          Şirketler yüklenemedi. Bağlantınızı kontrol edip tekrar deneyin.
        </Alert>
      )}
      {state === "ready" && items.length === 0 && (
        <div data-testid="workspaces-empty" style={{ ...card, display: "grid", gap: 12, justifyItems: "start" }}>
          <h3 style={{ margin: 0, fontSize: 18 }}>İlk şirketini oluştur</h3>
          <p style={{ margin: 0, color: ui.muted }}>Şirketler (ör. bir creator hesabı ya da yerel bir işletme) verisini birbirinden ayrı tutar.</p>
          <button type="button" style={primaryButton} onClick={() => open({ mode: "create" })}>İlk şirketini oluştur</button>
        </div>
      )}
      {state === "ready" && items.length > 0 && (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 12 }}>
          {items.map((w) => (
            <li key={w.id} style={{ ...card, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div style={{ display: "grid", gap: 4 }}>
                <span style={{ fontSize: 16, fontWeight: 600 }}>{w.name}</span>
                <span style={{ fontSize: 14, color: ui.muted }}>
                  {WORKSPACE_KIND_LABELS[w.kind]} · {w.memberCount ?? 1} üye
                </span>
              </div>
              <button type="button" style={secondaryButton} aria-label={`${w.name} şirketini düzenle`} onClick={() => open({ mode: "edit", workspace: w })}>
                Düzenle
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
