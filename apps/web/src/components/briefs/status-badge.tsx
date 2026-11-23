import React from "react";
import type { ApplicationOutcome, BriefStatus } from "@bdm/shared";

type Tone = { label: string; bg: string; fg: string; bd: string };

export const STATUS_TONES: Record<BriefStatus, Tone> = {
  draft: { label: "Taslak", bg: "#1F2937", fg: "#E5E7EB", bd: "#4B5563" },
  published: { label: "Yayında", bg: "#1E1B4B", fg: "#C7D2FE", bd: "#4F46E5" },
  assigned: { label: "Atandı", bg: "#0F1D3A", fg: "#BFDBFE", bd: "#1E40AF" },
  submitted: { label: "Teslim edildi", bg: "#2A1F08", fg: "#FCD34D", bd: "#92400E" },
  approved: { label: "Onaylandı", bg: "#062A1E", fg: "#6EE7B7", bd: "#047857" },
  completed: { label: "Tamamlandı", bg: "#042F2E", fg: "#5EEAD4", bd: "#0F766E" },
  cancelled: { label: "İptal edildi", bg: "#2A1215", fg: "#FCA5A5", bd: "#991B1B" },
};

export const OUTCOME_TONES: Record<ApplicationOutcome, Tone> = {
  pending: { label: "Başvuru beklemede", bg: "#1E1B4B", fg: "#C7D2FE", bd: "#4F46E5" },
  selected: { label: "Seçildiniz", bg: "#062A1E", fg: "#6EE7B7", bd: "#047857" },
  not_selected: { label: "Seçilmedi", bg: "#1F2937", fg: "#D1D5DB", bd: "#4B5563" },
  brief_cancelled: { label: "Brief iptal edildi", bg: "#2A1215", fg: "#FCA5A5", bd: "#991B1B" },
  withdrawn: { label: "Geri çekildi", bg: "#1F2937", fg: "#D1D5DB", bd: "#4B5563" },
};

export const OPEN_TONE: Tone = { label: "Açık", bg: "#0F1D3A", fg: "#BFDBFE", bd: "#1E40AF" };
export const APPLIED_TONE: Tone = { label: "Başvurdunuz", bg: "#1E1B4B", fg: "#C7D2FE", bd: "#4F46E5" };

/** Status pill: carries its text, never colour alone (spec 0009 accessibility). */
export function Pill({ tone, srPrefix }: { tone: Tone; srPrefix?: string }) {
  return (
    <span
      data-testid="status-pill"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        padding: "3px 10px",
        borderRadius: 999,
        background: tone.bg,
        border: `1px solid ${tone.bd}`,
        color: tone.fg,
        fontSize: 12,
        fontWeight: 700,
      }}
    >
      <span aria-hidden="true" style={{ width: 6, height: 6, borderRadius: 999, background: tone.fg }} />
      {srPrefix ? <span className="bdm-sr">{srPrefix}</span> : null}
      {tone.label}
    </span>
  );
}

export function StatusBadge({ status }: { status: BriefStatus }) {
  return <Pill tone={STATUS_TONES[status]} srPrefix="Durum: " />;
}

export function OutcomeBadge({ outcome }: { outcome: ApplicationOutcome }) {
  return <Pill tone={OUTCOME_TONES[outcome]} srPrefix="Başvuru: " />;
}

/** Shared tokens for the briefs screens (design: spec 0009, version 5). */
export const ui = {
  bg: "#0B0F19",
  surface: "#111827",
  panel: "#0F1629",
  border: "#1F2937",
  inputBorder: "#374151",
  text: "#F3F4F6",
  muted: "#9CA3AF",
  primary: "#4F46E5",
  link: "#A5B4FC",
  errorBg: "#2A1215",
  errorBd: "#7F1D1D",
  errorFg: "#FCA5A5",
  infoBg: "#0F1D3A",
  infoBd: "#1E40AF",
  infoFg: "#BFDBFE",
};

export const primaryButton: React.CSSProperties = {
  minHeight: 46,
  padding: "0 18px",
  border: 0,
  borderRadius: 10,
  background: ui.primary,
  color: "#FFFFFF",
  font: "inherit",
  fontSize: 15,
  fontWeight: 600,
  cursor: "pointer",
};

export const busyButton: React.CSSProperties = {
  ...primaryButton,
  background: "#312E81",
  color: "#C7D2FE",
  cursor: "not-allowed",
};

export const secondaryButton: React.CSSProperties = {
  minHeight: 46,
  padding: "0 16px",
  borderRadius: 10,
  border: "1px solid #4B5563",
  background: "transparent",
  color: "#E5E7EB",
  font: "inherit",
  fontSize: 15,
  fontWeight: 600,
  cursor: "pointer",
};

export const dangerButton: React.CSSProperties = {
  ...secondaryButton,
  border: `1px solid ${ui.errorBd}`,
  color: ui.errorFg,
};

export const card: React.CSSProperties = {
  padding: 24,
  borderRadius: 16,
  background: ui.surface,
  border: `1px solid ${ui.border}`,
};

export const inputStyle = (invalid: boolean): React.CSSProperties => ({
  height: 46,
  boxSizing: "border-box",
  padding: "0 14px",
  borderRadius: 8,
  border: invalid ? "2px solid #F87171" : `1px solid ${ui.inputBorder}`,
  background: ui.bg,
  color: ui.text,
  font: "inherit",
  fontSize: 16,
});

/** Visually-hidden text and the focus ring (inline styles cannot express them). */
export function BriefsStyles() {
  return (
    <style>{`.bdm-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.bdm-briefs a:focus-visible,.bdm-briefs button:focus-visible,.bdm-briefs input:focus-visible,.bdm-briefs select:focus-visible,.bdm-briefs textarea:focus-visible{outline:3px solid #A5B4FC;outline-offset:2px}
@media (prefers-reduced-motion: reduce){.bdm-briefs *{transition:none!important;animation:none!important}}`}</style>
  );
}

export function Alert({
  tone,
  title,
  children,
  action,
}: {
  tone: "error" | "info";
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  const t =
    tone === "error"
      ? { bg: ui.errorBg, bd: ui.errorBd, fg: ui.errorFg }
      : { bg: ui.infoBg, bd: ui.infoBd, fg: ui.infoFg };
  return (
    <div
      role="alert"
      style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 12,
        padding: "14px 16px",
        borderRadius: 10,
        background: t.bg,
        border: `1px solid ${t.bd}`,
        color: t.fg,
        fontSize: 14,
        lineHeight: 1.5,
      }}
    >
      <span>
        <strong style={{ fontWeight: 600 }}>{title}</strong>
        {children ? <> {children}</> : null}
      </span>
      {action}
    </div>
  );
}
