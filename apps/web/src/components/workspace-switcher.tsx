import React from "react";
import { WORKSPACE_ROLE_LABELS, type Workspace } from "@bdm/shared";
import { ui } from "./briefs/status-badge";

/**
 * Spec 0010 R-7: the member moves between the workspaces they can reach. A native select is the
 * accessible choice list (keyboard, screen readers); the chosen workspace is announced politely.
 */
export function WorkspaceSwitcher({
  workspaces,
  currentId,
  onChange,
}: {
  workspaces: Workspace[];
  currentId: string;
  onChange: (id: string) => void;
}) {
  const current = workspaces.find((w) => w.id === currentId);
  return (
    <div data-testid="workspace-switcher" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
      {workspaces.length > 1 ? (
        <>
          <label htmlFor="ws-select" style={{ fontSize: 13, color: ui.muted, fontWeight: 600 }}>Şirket</label>
          <select
            id="ws-select"
            value={currentId}
            onChange={(e) => onChange(e.target.value)}
            style={{
              minHeight: 44,
              padding: "0 12px",
              borderRadius: 8,
              border: `1px solid ${ui.inputBorder}`,
              background: ui.bg,
              color: ui.text,
              font: "inherit",
              fontSize: 15,
            }}
          >
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>{w.name}</option>
            ))}
          </select>
        </>
      ) : (
        <span style={{ fontSize: 15, fontWeight: 600 }}>
          <span className="bdm-sr">Şirket: </span>{current?.name}
        </span>
      )}
      {current && (
        <span
          data-testid="workspace-role"
          style={{ padding: "2px 8px", borderRadius: 999, background: "#1E1B4B", color: "#C7D2FE", fontSize: 12, fontWeight: 600 }}
        >
          <span className="bdm-sr">Bu şirketteki rolün: </span>
          {WORKSPACE_ROLE_LABELS[current.role]}
        </span>
      )}
      <span className="bdm-sr" aria-live="polite">{current ? `Seçili şirket: ${current.name}` : ""}</span>
    </div>
  );
}
