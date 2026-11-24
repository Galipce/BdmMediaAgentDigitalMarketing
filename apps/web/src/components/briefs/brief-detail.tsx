import React, { useState } from "react";
import type { Applicant, BriefView } from "@bdm/shared";
import { CATEGORY_LABELS, formatCents, formatDateTime } from "../../lib/briefs-client";
import { Alert, StatusBadge, busyButton, card, dangerButton, inputStyle, primaryButton, secondaryButton, ui } from "./status-badge";

export type DetailAction =
  | "publish"
  | "edit"
  | "cancel"
  | "assign"
  | "approve"
  | "revision"
  | "complete"
  | "apply"
  | "withdraw"
  | "submit";

export type DetailNotice =
  | { kind: "rejected"; message: string }
  | { kind: "changed" }
  | { kind: "offline" };

export interface BriefDetailProps {
  role: "brand" | "creator" | "admin";
  userEmail: string;
  brief?: BriefView;
  notFound?: boolean;
  loading?: boolean;
  applicants?: Applicant[];
  busy?: DetailAction | false;
  notice?: DetailNotice;
  urlError?: string;
  onAction?: (action: DetailAction, arg?: string) => void;
  onBack?: () => void;
  /** Offered with every "Sunucuya ulaşılamıyor." notice (spec States): re-sends the action that
   *  went offline, or reloads the brief when opening or reloading it failed. */
  onRetry?: () => void;
}

const BUSY_LABEL: Partial<Record<DetailAction, string>> = {
  publish: "Yayınlanıyor…",
  cancel: "İptal ediliyor…",
  assign: "Atanıyor…",
  approve: "Onaylanıyor…",
  revision: "Gönderiliyor…",
  complete: "Tamamlanıyor…",
  apply: "Başvuruluyor…",
  withdraw: "Geri çekiliyor…",
  submit: "Teslim ediliyor…",
};

function ActionButton({
  action,
  label,
  busy,
  onAction,
  variant = "primary",
  arg,
  ariaLabel,
  describedBy,
}: {
  action: DetailAction;
  label: string;
  busy: DetailAction | false;
  onAction?: BriefDetailProps["onAction"];
  variant?: "primary" | "secondary" | "danger";
  arg?: string;
  ariaLabel?: string;
  describedBy?: string;
}) {
  const isBusy = busy !== false;
  const mine = busy === action;
  const base = variant === "primary" ? primaryButton : variant === "danger" ? dangerButton : secondaryButton;
  const style = isBusy ? (variant === "primary" ? busyButton : { ...base, color: "#6B7280", cursor: "not-allowed" }) : base;
  return (
    <button
      type="button"
      disabled={isBusy}
      aria-disabled={isBusy}
      aria-label={ariaLabel}
      aria-describedby={describedBy}
      onClick={() => (isBusy ? undefined : onAction?.(action, arg))}
      style={style}
    >
      {mine ? BUSY_LABEL[action] ?? label : label}
    </button>
  );
}

export function BriefDetail({
  role,
  userEmail,
  brief,
  notFound,
  loading,
  applicants = [],
  busy = false,
  notice,
  urlError,
  onAction,
  onBack,
  onRetry,
}: BriefDetailProps) {
  const [url, setUrl] = useState("");
  const back = (
    <button type="button" onClick={onBack} style={{ ...secondaryButton, border: 0, padding: 0, color: ui.link, alignSelf: "flex-start", minHeight: 44 }}>
      ‹ {role === "creator" ? "Briefler" : "Briefleriniz"}
    </button>
  );

  if (notFound) {
    return (
      <div data-testid="brief-not-found" style={{ display: "flex", flexDirection: "column", gap: 22 }}>
        {back}
        <section aria-labelledby="nf-title" style={{ ...card, padding: "64px 24px", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 14 }}>
          <h1 id="nf-title" style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>
            Brief bulunamadı
          </h1>
          <p style={{ margin: 0, maxWidth: 460, fontSize: 15, lineHeight: 1.6, color: ui.muted }}>
            Bu brief yok ya da görüntüleme yetkiniz yok. Bağlantıyı kontrol edin veya brief listenize dönün.
          </p>
          <button type="button" onClick={onBack} style={primaryButton}>
            Briefler’e dön
          </button>
        </section>
      </div>
    );
  }

  const retryButton = onRetry ? (
    <button type="button" onClick={onRetry} style={{ ...secondaryButton, minHeight: 44, border: `1px solid ${ui.errorBd}`, color: ui.errorFg }}>
      Tekrar dene
    </button>
  ) : undefined;

  if (!brief && notice && !loading) {
    return (
      <div data-testid="detail-open-failed" style={{ display: "flex", flexDirection: "column", gap: 22 }}>
        {back}
        <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>Brief açılamadı</h1>
        {notice.kind === "rejected" ? (
          <Alert tone="error" title="İşlem yapılamadı.">{notice.message}</Alert>
        ) : (
          <Alert tone="error" title="Sunucuya ulaşılamıyor." action={retryButton}>
            Brief yüklenemedi. Bağlantınızı kontrol edip tekrar deneyin.
          </Alert>
        )}
      </div>
    );
  }

  if (loading || !brief) {
    return (
      <div aria-busy="true" data-testid="detail-loading" style={{ display: "flex", flexDirection: "column", gap: 22 }}>
        {back}
        <p role="status" className="bdm-sr">
          Brief yükleniyor
        </p>
        <div aria-hidden="true" style={{ ...card, height: 320 }} />
      </div>
    );
  }

  const b = brief;
  const isManager = role === "admin" || role === "brand";
  const isBrandOwner = role === "brand";
  const canCancel = isBrandOwner && ["draft", "published", "assigned"].includes(b.status);

  let aside: React.ReactNode = null;
  if (isManager) {
    if (b.status === "draft" && isBrandOwner) {
      aside = (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Taslak</h2>
          <p style={{ margin: 0, fontSize: 14, color: ui.muted, lineHeight: 1.55 }}>Yalnızca siz görüyorsunuz. Yayınladığınızda creator’lar başvurabilir ve içerik kilitlenir.</p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
            <ActionButton action="publish" label="Yayınla" busy={busy} onAction={onAction} />
            <ActionButton action="edit" label="Düzenle" busy={busy} onAction={onAction} variant="secondary" />
          </div>
        </>
      );
    } else if (b.status === "published") {
      aside = applicants.length ? (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Başvuranlar ({applicants.length})</h2>
          <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>Yalnızca bu briefe başvuran creator’lar listelenir. Bir creator’ı atadığınızda brief açık listeden çıkar.</p>
          <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 10 }}>
            {applicants.map((a) => (
              <li key={a.creatorId} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 10, padding: "12px 14px", borderRadius: 10, background: ui.bg, border: `1px solid ${ui.border}` }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
                  <span style={{ fontSize: 14, fontWeight: 600, overflowWrap: "anywhere" }}>{a.email}</span>
                  <span style={{ fontSize: 13, color: ui.muted }}>Başvurdu: {formatDateTime(a.appliedAt)}</span>
                </div>
                {isBrandOwner ? <ActionButton action="assign" arg={a.creatorId} label="Ata" ariaLabel={`${a.email} adlı creator’ı ata`} busy={busy} onAction={onAction} /> : null}
              </li>
            ))}
          </ul>
        </>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 20, borderRadius: 12, border: "1px dashed #374151", textAlign: "center", alignItems: "center" }}>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Henüz başvuru yok</h2>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: ui.muted }}>Brief yayında. Creator’lar başvurdukça burada görünecek ve birini atayabileceksiniz.</p>
        </div>
      );
    } else if (b.status === "assigned") {
      aside = (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Üretimde</h2>
          <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>Atanan: <strong style={{ color: ui.text }}>{b.assignedCreatorEmail}</strong> · teslimat bekleniyor.</p>
        </>
      );
    } else if (b.status === "submitted" || b.status === "approved" || b.status === "completed") {
      aside = (
        <div aria-busy={busy !== false} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Teslimat</h2>
          <dl style={{ margin: 0, display: "flex", flexDirection: "column", gap: 10, fontSize: 14 }}>
            <div><dt style={{ color: ui.muted }}>Creator</dt><dd style={{ margin: 0, fontWeight: 600 }}>{b.assignedCreatorEmail}</dd></div>
            {b.deliverableUrl ? (
              <div><dt style={{ color: ui.muted }}>Bağlantı</dt><dd style={{ margin: 0 }}><a href={b.deliverableUrl} target="_blank" rel="noopener noreferrer" style={{ color: ui.link, fontWeight: 600, overflowWrap: "anywhere" }}>{b.deliverableUrl}</a></dd></div>
            ) : null}
          </dl>
          {b.status === "submitted" && isBrandOwner ? (
            <>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                <ActionButton action="approve" label="Onayla" busy={busy} onAction={onAction} />
                <ActionButton action="revision" label="Revizyon iste" busy={busy} onAction={onAction} variant="secondary" />
              </div>
              {busy !== false ? <p role="status" style={{ margin: 0, fontSize: 13, color: ui.muted }}>İşlem gönderiliyor. Tamamlanana kadar başka işlem yapılamaz.</p> : null}
              <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>Revizyon istediğinizde bağlantı temizlenir ve aynı creator yeniden teslim eder.</p>
            </>
          ) : null}
          {b.status === "approved" && isBrandOwner ? <ActionButton action="complete" label="Tamamla" busy={busy} onAction={onAction} /> : null}
        </div>
      );
    }
  } else {
    // creator
    if (b.status === "published" && !b.myApplication) {
      aside = (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Bu briefe başvurun</h2>
          <div id="apply-privacy" style={{ padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.5 }}>
            Başvurduğunuzda e-posta adresiniz (<strong style={{ fontWeight: 600 }}>{userEmail}</strong>) yalnızca bu briefin markasına görünür.
          </div>
          <ActionButton action="apply" label="Başvur" busy={busy} onAction={onAction} describedBy="apply-privacy" />
          <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Marka atama yapana kadar başvurunuzu geri çekebilirsiniz.</p>
        </>
      );
    } else if (b.status === "published" && b.myApplication) {
      aside = (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Başvurunuz</h2>
          <p role="status" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: "#1E1B4B", border: "1px solid #4F46E5", color: "#C7D2FE", fontSize: 14 }}>
            <strong style={{ fontWeight: 600 }}>Başvurdunuz</strong> · {formatDateTime(b.myApplication.appliedAt)} · marka henüz atama yapmadı
          </p>
          <ActionButton action="withdraw" label="Başvuruyu geri çek" busy={busy} onAction={onAction} variant="secondary" />
        </>
      );
    } else if (b.status === "assigned") {
      aside = (
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            if (busy === false) onAction?.("submit", url);
          }}
          style={{ display: "flex", flexDirection: "column", gap: 14 }}
        >
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>İçeriği teslim edin</h2>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <label htmlFor="d-url" style={{ fontSize: 14, fontWeight: 500, color: "#E5E7EB" }}>Teslimat bağlantısı</label>
            <input id="d-url" type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} aria-invalid={!!urlError} aria-describedby={urlError ? "d-url-error d-url-hint" : "d-url-hint"} style={inputStyle(!!urlError)} />
            {urlError ? <p id="d-url-error" style={{ margin: 0, fontSize: 13, color: "#FCA5A5" }}>{urlError}</p> : null}
            <p id="d-url-hint" style={{ margin: 0, fontSize: 13, color: ui.muted }}>Videonun izlenebildiği bağlantı (ör. https://…). Teslimden sonra değiştirilemez.</p>
          </div>
          <button type="submit" disabled={busy !== false} aria-disabled={busy !== false} style={busy !== false ? busyButton : primaryButton}>
            {busy === "submit" ? "Teslim ediliyor…" : "Teslim et"}
          </button>
        </form>
      );
    } else if (b.status === "cancelled") {
      aside = (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Teslim alınmıyor</h2>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: ui.muted }}>Bu brief iptal edildiği için artık teslimat kabul etmiyor.</p>
        </>
      );
    } else {
      aside = (
        <>
          <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Teslimatınız</h2>
          {b.deliverableUrl ? <a href={b.deliverableUrl} target="_blank" rel="noopener noreferrer" style={{ color: ui.link, fontWeight: 600, overflowWrap: "anywhere" }}>{b.deliverableUrl}</a> : null}
          <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>{b.status === "submitted" ? "Marka inceliyor." : "Marka teslimatınızı onayladı."}</p>
        </>
      );
    }
  }

  return (
    <div data-testid="brief-detail" style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      {back}
      {notice?.kind === "changed" ? (
        <Alert tone="info" title="Brief bu arada değişti.">
          İşleminiz kaydedilmedi. Aşağıda briefin güncel hali var.
        </Alert>
      ) : null}
      {notice?.kind === "rejected" ? <Alert tone="error" title="İşlem yapılamadı.">{notice.message}</Alert> : null}
      {notice?.kind === "offline" ? (
        <Alert tone="error" title="Sunucuya ulaşılamıyor." action={retryButton}>
          İşlem gönderilemedi. Bağlantınızı kontrol edip tekrar deneyin.
        </Alert>
      ) : null}

      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          <StatusBadge status={b.status} />
          <span style={{ padding: "3px 10px", borderRadius: 999, background: ui.border, color: "#D1D5DB", fontSize: 12, fontWeight: 600 }}>{CATEGORY_LABELS[b.category] ?? b.category}</span>
        </div>
        <h1 style={{ margin: 0, fontSize: 28, lineHeight: 1.25, fontWeight: 700 }}>{b.title}</h1>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 24, alignItems: "flex-start" }}>
        <section aria-label="Brief bilgileri" style={{ ...card, flex: "999 1 520px", minWidth: 0, display: "flex", flexDirection: "column", gap: 20 }}>
          <dl style={{ margin: 0, display: "flex", flexWrap: "wrap", gap: 16 }}>
            <div style={{ flex: "1 1 140px" }}><dt style={{ fontSize: 13, color: ui.muted }}>Bütçe</dt><dd style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>{formatCents(b.budgetCents)}</dd></div>
            <div style={{ flex: "1 1 140px" }}><dt style={{ fontSize: 13, color: ui.muted }}>Son teslim</dt><dd style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>{formatDateTime(b.deadline)}</dd></div>
            <div style={{ flex: "1 1 140px" }}><dt style={{ fontSize: 13, color: ui.muted }}>Son güncelleme</dt><dd style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>{formatDateTime(b.updatedAt)}</dd></div>
          </dl>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Açıklama</h2>
            <p style={{ margin: 0, fontSize: 15, lineHeight: 1.65, color: "#D1D5DB", maxWidth: "68ch", whiteSpace: "pre-line" }}>{b.description}</p>
          </div>
          {b.guidelines.length ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Yönergeler</h2>
              <ol style={{ margin: 0, paddingLeft: 20, display: "flex", flexDirection: "column", gap: 6, fontSize: 15, lineHeight: 1.5, color: "#D1D5DB" }}>
                {b.guidelines.map((g, i) => <li key={i}>{g}</li>)}
              </ol>
            </div>
          ) : null}
        </section>

        <aside aria-label={isManager ? "Brief işlemleri" : "Başvuru ve teslim"} style={{ ...card, flex: "1 1 340px", minWidth: 0, display: "flex", flexDirection: "column", gap: 16 }}>
          {aside}
          {canCancel ? <ActionButton action="cancel" label="Briefi iptal et" busy={busy} onAction={onAction} variant="danger" /> : null}
        </aside>
      </div>
    </div>
  );
}
