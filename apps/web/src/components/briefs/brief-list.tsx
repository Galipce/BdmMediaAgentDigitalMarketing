import React from "react";
import type { BriefStatus, BriefView, MyApplication } from "@bdm/shared";
import { CATEGORY_LABELS, formatCents, formatDateTime } from "../../lib/briefs-client";
import {
  Alert,
  APPLIED_TONE,
  OPEN_TONE,
  OutcomeBadge,
  Pill,
  StatusBadge,
  STATUS_TONES,
  primaryButton,
  secondaryButton,
  ui,
} from "./status-badge";

export type ListState = "loading" | "loaded" | "offline";
export type CreatorView = "open" | "mine";
export type StatusFilter = "all" | BriefStatus;

const FILTERS: { key: StatusFilter; label: string }[] = [
  { key: "all", label: "Tümü" },
  { key: "draft", label: "Taslak" },
  { key: "published", label: "Yayında" },
  { key: "assigned", label: "Atandı" },
  { key: "submitted", label: "Teslim edildi" },
  { key: "approved", label: "Onaylandı" },
  { key: "completed", label: "Tamamlandı" },
  { key: "cancelled", label: "İptal edildi" },
];

export interface BriefListProps {
  role: "brand" | "creator" | "admin";
  state: ListState;
  briefs?: BriefView[];
  applications?: MyApplication[];
  view?: CreatorView;
  filter?: StatusFilter;
  onFilter?: (f: StatusFilter) => void;
  onViewChange?: (v: CreatorView) => void;
  onOpen?: (id: string) => void;
  onCreate?: () => void;
  onRetry?: () => void;
}

function brandMeta(b: BriefView): string {
  const updated = `güncellendi ${formatDateTime(b.updatedAt)}`;
  switch (b.status) {
    case "draft":
      return `Yayınlanmadı — yalnızca siz görüyorsunuz · ${updated}`;
    case "published":
      return `${b.applicantCount ?? 0} başvuru · ${updated}`;
    case "submitted":
      return `Teslimat onayınızı bekliyor · ${updated}`;
    default:
      return b.assignedCreatorEmail ? `Atanan: ${b.assignedCreatorEmail} · ${updated}` : updated;
  }
}

const OUTCOME_META: Record<MyApplication["outcome"], string> = {
  pending: "Marka henüz atama yapmadı",
  selected: "Size atandı",
  not_selected: "Marka başka bir creator seçti · detay artık görünmez",
  brief_cancelled: "Marka briefi iptal etti · detay artık görünmez",
  withdrawn: "Başvurunuzu geri çektiniz",
};

function Row({
  title,
  badges,
  meta,
  budgetCents,
  deadline,
  onOpen,
}: {
  title: string;
  badges: React.ReactNode;
  meta: string;
  budgetCents: number;
  deadline: string;
  onOpen?: () => void;
}) {
  return (
    <li
      style={{
        padding: "18px 22px",
        borderRadius: 14,
        background: ui.surface,
        border: `1px solid ${ui.border}`,
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "14px 24px",
      }}
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 10, minWidth: 0, flex: "999 1 420px" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>{badges}</div>
        <h2 style={{ margin: 0, fontSize: 17, fontWeight: 600, lineHeight: 1.4 }}>
          {onOpen ? (
            <button
              type="button"
              onClick={onOpen}
              style={{ all: "unset", cursor: "pointer", color: ui.text, minHeight: 24 }}
            >
              {title}
            </button>
          ) : (
            <span>{title}</span>
          )}
        </h2>
        <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>{meta}</p>
      </div>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4, flex: "1 1 160px" }}>
        <span style={{ fontSize: 18, fontWeight: 700, fontVariantNumeric: "tabular-nums" }}>
          {formatCents(budgetCents)}
        </span>
        <span style={{ fontSize: 13, color: ui.muted }}>Son teslim: {formatDateTime(deadline)}</span>
      </div>
    </li>
  );
}

function CategoryPill({ category }: { category: string }) {
  return (
    <span style={{ padding: "3px 10px", borderRadius: 999, background: ui.border, color: "#D1D5DB", fontSize: 12, fontWeight: 600 }}>
      {CATEGORY_LABELS[category] ?? category}
    </span>
  );
}

export function BriefList({
  role,
  state,
  briefs = [],
  applications = [],
  view = "open",
  filter = "all",
  onFilter,
  onViewChange,
  onOpen,
  onCreate,
  onRetry,
}: BriefListProps) {
  const isCreator = role === "creator";
  const mine = isCreator && view === "mine";
  const shown = isCreator || filter === "all" ? briefs : briefs.filter((b) => b.status === filter);
  const count = mine ? applications.length : shown.length;
  const empty = state === "loaded" && count === 0;

  const title = !isCreator ? "Briefleriniz" : mine ? "Başvurularım ve işlerim" : "Açık briefler";
  const sub = !isCreator
    ? "Oluşturduğunuz tüm briefler; taslaklar yalnızca size görünür."
    : mine
    ? "Başvurduğunuz briefler ve size atanan işler."
    : "Markaların yayınladığı ve başvuruya açık briefler.";

  let emptyTitle = "Henüz briefiniz yok";
  let emptyBody = "Bir brief oluşturup yayınladığınızda creator’lar başvurabilir. Taslaklar yalnızca size görünür.";
  if (!isCreator && filter !== "all" && briefs.length > 0) {
    emptyTitle = "Bu durumda brief yok";
    emptyBody = "Başka bir durum filtresi seçin.";
  } else if (isCreator && !mine) {
    emptyTitle = "Şu an açık brief yok";
    emptyBody = "Markalar yeni brief yayınladığında burada görünür. Başvurularınız “Başvurularım ve işlerim” görünümünde.";
  } else if (mine) {
    emptyTitle = "Henüz başvurunuz yok";
    emptyBody = "Açık briefler arasından size uyanlara başvurabilirsiniz.";
  }

  const viewTab = (v: CreatorView, label: string) => (
    <button
      type="button"
      aria-pressed={view === v}
      onClick={() => onViewChange?.(v)}
      style={{
        minHeight: 44,
        padding: "0 16px",
        borderRadius: 8,
        border: 0,
        background: view === v ? "#1E1B4B" : "transparent",
        color: view === v ? "#E0E7FF" : "#D1D5DB",
        font: "inherit",
        fontSize: 15,
        fontWeight: 600,
        cursor: "pointer",
      }}
    >
      {label}
    </button>
  );

  return (
    <div data-testid="brief-list" style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", justifyContent: "space-between", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
          <h1 style={{ margin: 0, fontSize: 28, fontWeight: 700, letterSpacing: "-0.01em" }}>{title}</h1>
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>{sub}</p>
        </div>
        {role === "brand" ? (
          <button type="button" onClick={onCreate} style={primaryButton}>
            + Yeni brief
          </button>
        ) : null}
      </div>

      {isCreator ? (
        <div
          role="group"
          aria-label="Brief görünümü"
          style={{ display: "flex", flexWrap: "wrap", gap: 4, padding: 4, borderRadius: 12, background: ui.surface, border: `1px solid ${ui.border}`, alignSelf: "flex-start" }}
        >
          {viewTab("open", "Açık briefler")}
          {viewTab("mine", "Başvurularım ve işlerim")}
        </div>
      ) : null}

      {!isCreator && state === "loaded" && briefs.length > 0 ? (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div role="group" aria-label="Duruma göre filtrele" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                aria-pressed={filter === f.key}
                onClick={() => onFilter?.(f.key)}
                style={{
                  minHeight: 40,
                  padding: "0 14px",
                  borderRadius: 999,
                  border: `1px solid ${filter === f.key ? "#4F46E5" : "#374151"}`,
                  background: filter === f.key ? "#1E1B4B" : "transparent",
                  color: filter === f.key ? "#E0E7FF" : "#D1D5DB",
                  font: "inherit",
                  fontSize: 14,
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                {f.label}
              </button>
            ))}
          </div>
          <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Son güncellenen önce</p>
        </div>
      ) : null}

      {state === "offline" ? (
        <Alert
          tone="error"
          title="Sunucuya ulaşılamıyor."
          action={
            <button type="button" onClick={onRetry} style={{ ...secondaryButton, minHeight: 44, border: `1px solid ${ui.errorBd}`, color: ui.errorFg }}>
              Tekrar dene
            </button>
          }
        >
          Briefler yüklenemedi. Bağlantınızı kontrol edip tekrar deneyin.
        </Alert>
      ) : null}

      {state === "loading" ? (
        <div aria-busy="true" data-testid="list-loading" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <p role="status" className="bdm-sr" style={{ margin: 0 }}>
            Briefler yükleniyor
          </p>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} aria-hidden="true" style={{ padding: "20px 22px", borderRadius: 14, background: ui.surface, border: `1px solid ${ui.border}`, display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ width: 84, height: 22, borderRadius: 999, background: ui.border }} />
              <div style={{ width: "62%", height: 20, borderRadius: 6, background: ui.border }} />
              <div style={{ width: "38%", height: 14, borderRadius: 6, background: "#182133" }} />
            </div>
          ))}
        </div>
      ) : null}

      {empty ? (
        <section
          aria-labelledby="briefs-empty-title"
          data-testid="briefs-empty-state"
          style={{ padding: "56px 24px", borderRadius: 16, border: "1px dashed #374151", background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 14 }}
        >
          <h2 id="briefs-empty-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>
            {emptyTitle}
          </h2>
          <p style={{ margin: 0, maxWidth: 440, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>{emptyBody}</p>
          {role === "brand" && briefs.length === 0 ? (
            <button type="button" onClick={onCreate} style={primaryButton}>
              İlk briefinizi oluşturun
            </button>
          ) : null}
          {mine ? (
            <button type="button" onClick={() => onViewChange?.("open")} style={primaryButton}>
              Açık brieflere git
            </button>
          ) : null}
        </section>
      ) : null}

      {state === "loaded" && !empty && !mine ? (
        <ul aria-label={title} style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 12 }}>
          {shown.map((b) => (
            <Row
              key={b.id}
              title={b.title}
              badges={
                <>
                  {isCreator ? <Pill tone={b.myApplication ? APPLIED_TONE : OPEN_TONE} /> : <StatusBadge status={b.status} />}
                  <CategoryPill category={b.category} />
                </>
              }
              meta={isCreator ? `Yayınlandı · ${b.guidelines.length} yönerge` : brandMeta(b)}
              budgetCents={b.budgetCents}
              deadline={b.deadline}
              onOpen={() => onOpen?.(b.id)}
            />
          ))}
        </ul>
      ) : null}

      {state === "loaded" && !empty && mine ? (
        <ul aria-label="Başvurularınız" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 12 }}>
          {applications.map((a, i) => (
            <Row
              key={a.briefId ?? `${a.title}-${i}`}
              title={a.title}
              badges={
                <>
                  <OutcomeBadge outcome={a.outcome} />
                  <CategoryPill category={a.category} />
                </>
              }
              meta={a.outcome === "selected" && a.briefStatus ? `${OUTCOME_META.selected} · brief durumu: ${STATUS_TONES[a.briefStatus].label}` : OUTCOME_META[a.outcome]}
              budgetCents={a.budgetCents}
              deadline={a.deadline}
              onOpen={a.briefVisible && a.briefId ? () => onOpen?.(a.briefId as string) : undefined}
            />
          ))}
        </ul>
      ) : null}
    </div>
  );
}
