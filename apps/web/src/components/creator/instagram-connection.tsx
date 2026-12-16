"use client";

import React from "react";
import { instagramExpiryWarning, type InstagramConnection, type InstagramReturn } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { busyButton, card, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0018 R-1–R-5: the Instagram connection card (designs `CxmConnect`, `CxmConnected`). Only a
   manager connects, reconnects and removes; every role sees the state. Texts as in the design. */

const DATE = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", year: "numeric" });

/** The locative suffix of a year as read aloud (2026'da, 2027'de, 2030'da, 2040'ta). */
export function yearSuffix(year: number): string {
  const ones: Record<number, string> = { 1: "de", 2: "de", 3: "te", 4: "te", 5: "te", 6: "da", 7: "de", 8: "de", 9: "da" };
  const tens: Record<number, string> = { 1: "da", 2: "de", 3: "da", 4: "ta", 5: "de", 6: "ta", 7: "te", 8: "de", 9: "da" };
  if (year % 10) return ones[year % 10];
  if (year % 100) return tens[Math.floor(year / 10) % 10];
  return "de"; // yüz, bin
}

export function endsOn(iso: string): string {
  const d = new Date(iso);
  return `${DATE.format(d)}'${yearSuffix(d.getFullYear())}`;
}

export const alertBox = (bg: string, bd: string, fg: string): React.CSSProperties => ({
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  justifyContent: "space-between",
  gap: 12,
  padding: "14px 16px",
  borderRadius: 10,
  background: bg,
  border: `1px solid ${bd}`,
  color: fg,
  fontSize: 14,
  lineHeight: 1.45,
});

export const ERROR_TONE = [ui.errorBg, ui.errorBd, ui.errorFg] as const;
export const WARN_TONE = ["#2A1F0A", "#854D0E", "#FDE68A"] as const;
export const NOTE_TONE = [ui.surface, ui.inputBorder, "#D1D5DB"] as const;

const InstagramIcon = () => (
  <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#A5B4FC" strokeWidth="2">
    <rect x="3" y="3" width="18" height="18" rx="5" />
    <circle cx="12" cy="12" r="4" />
    <circle cx="17.5" cy="6.5" r="1" />
  </svg>
);

const RETURN_TEXT: Record<Exclude<InstagramReturn, "connected">, { title: string; body: string; retry: boolean }> = {
  not_professional: {
    title: "Bu hesap profesyonel değil.",
    body: "Instagram'da hesabı Creator ya da Business hesaba çevirip tekrar deneyin.",
    retry: true,
  },
  missing_permission: {
    title: "Gerekli izinlerden biri verilmedi.",
    body: "Tekrar bağlanırken istenen izinlerin hepsini onaylayın.",
    retry: true,
  },
  many_accounts: {
    title: "Birden fazla Instagram hesabı seçildi.",
    body: "Tekrar bağlanırken yalnızca bir hesap seçin; hiçbir şey kaydedilmedi.",
    retry: true,
  },
  failed: {
    title: "Instagram bağlantısı tamamlanamadı.",
    body: "Panelde hiçbir şey saklanmadı; tekrar deneyebilirsiniz.",
    retry: true,
  },
  denied: { title: "Bağlantı tamamlanmadı.", body: "Girişten vazgeçildi; hiçbir şey kaydedilmedi.", retry: false },
};

interface InstagramConnectionCardProps {
  connection: InstagramConnection;
  manager: boolean;
  returned: InstagramReturn | null;
  connecting: boolean;
  error: string | null;
  now: Date;
  onConnect: () => void;
  onRemove: () => void;
  removeRef?: React.Ref<HTMLButtonElement>;
}

export function InstagramConnectionCard({ connection, manager, returned, connecting, error, now, onConnect, onRemove, removeRef }: InstagramConnectionCardProps) {
  const notice = returned && returned !== "connected" ? RETURN_TEXT[returned] : null;
  const retryButton = (
    <button type="button" onClick={onConnect} aria-disabled={connecting} style={{ ...secondaryButton, flex: "none" }}>
      Tekrar dene
    </button>
  );
  return (
    <div data-testid="ig-connection" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div role="status" data-testid="ig-live">
        {connecting && <p style={{ ...alertBox(ui.infoBg, ui.infoBd, ui.infoFg), margin: 0 }}>Instagram giriş ekranına yönlendiriliyorsunuz…</p>}
        {returned === "connected" && connection.status === "linked" && (
          <p style={{ ...alertBox("#062A1E", "#047857", "#A7F3D0"), margin: 0 }}>Instagram bağlandı.</p>
        )}
        {notice && !notice.retry && (
          <p style={{ ...alertBox(...NOTE_TONE), margin: 0 }}>
            <span><strong style={{ color: ui.text }}>{notice.title}</strong> {notice.body}</span>
          </p>
        )}
      </div>
      <div role="alert" data-testid="ig-alert" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {notice && notice.retry && (
          <div style={alertBox(...ERROR_TONE)}>
            <span><strong>{notice.title}</strong> {notice.body}</span>
            {manager && retryButton}
          </div>
        )}
        {connection.status === "broken" && (
          <div style={alertBox(...ERROR_TONE)}>
            {manager ? (
              <>
                <span><strong>Instagram bağlantısı koptu.</strong> Erişim süresi doldu ya da izin geri alındı.</span>
                <button type="button" onClick={onConnect} aria-disabled={connecting} style={{ ...(connecting ? busyButton : primaryButton), flex: "none" }}>
                  {connecting ? "Yönlendiriliyor…" : "Yeniden bağla"}
                </button>
              </>
            ) : (
              <span><strong>Instagram bağlantısı koptu.</strong> Bu şirketin Yöneticisi yeniden bağlayabilir.</span>
            )}
          </div>
        )}
        {error && <div style={alertBox(...ERROR_TONE)}>{error}</div>}
      </div>

      {connection.status === "not_linked" &&
        (manager ? (
          <section aria-labelledby="cc-title" style={{ ...card, display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <InstagramIcon />
              <h2 id="cc-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Instagram hesabını bağlayın</h2>
            </div>
            <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: "#D1D5DB" }}>
              Hesap bağlanınca AI son gönderileri ve istatistikleri okuyup creator analizini hazırlar. Panel yalnızca şu izinleri ister:
            </p>
            <ul style={{ margin: 0, paddingLeft: 20, fontSize: 15, lineHeight: 1.6, color: "#D1D5DB" }}>
              <li>Profili ve gönderileri okuma</li>
              <li>Hesap istatistiklerini okuma</li>
            </ul>
            <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: ui.muted }}>
              Paylaşım, yorum ve mesaj izni istenmez. Yalnızca profesyonel (Creator ya da Business) hesap bağlanır; Facebook sayfası gerekmez.
            </p>
            <div>
              <button type="button" onClick={onConnect} aria-disabled={connecting} aria-busy={connecting} style={connecting ? busyButton : primaryButton}>
                {connecting ? "Yönlendiriliyor…" : "Instagram'ı bağla"}
              </button>
            </div>
          </section>
        ) : (
          <section aria-label="Instagram bağlantısı" style={{ padding: "20px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", gap: 6 }}>
            <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>Instagram hesabı bağlı değil</h2>
            <p style={{ margin: 0, fontSize: 15, color: ui.muted }}>Hesabı bu şirketin Yöneticisi bağlayabilir.</p>
          </section>
        ))}

      {connection.status !== "not_linked" && (
        <section aria-label="Instagram bağlantısı" style={{ padding: "16px 20px", borderRadius: 14, border: `1px solid ${ui.border}`, background: ui.surface, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <span style={{ fontSize: 16, fontWeight: 700, overflowWrap: "anywhere" }}>@{connection.username}</span>
              <span data-testid="ig-status" style={connection.status === "linked" ? { padding: "3px 10px", borderRadius: 999, background: "#052E1C", border: "1px solid #166534", color: "#86EFAC", fontSize: 12, fontWeight: 600 } : { padding: "3px 10px", borderRadius: 999, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 12, fontWeight: 600 }}>
                <span className="bdm-sr">Durum: </span>
                {connection.status === "linked" ? "Bağlı" : "Bağlantı koptu"}
              </span>
            </div>
            <span style={{ fontSize: 13, color: ui.muted }}>
              Bağlayan: {connection.linkedBy}
              {connection.linkedAt ? ` · ${formatDateTime(connection.linkedAt)}` : ""}
              {connection.linkedByActive ? "" : " · artık bu şirkette değil"}
            </span>
          </div>
          {manager && (
            <button ref={removeRef} type="button" onClick={onRemove} disabled={connecting} style={{ ...secondaryButton, flex: "none" }}>
              Bağlantıyı kaldır
            </button>
          )}
        </section>
      )}

      {instagramExpiryWarning(connection, now) && connection.accessExpiresAt && (
        <div role="status" data-testid="ig-expiry" style={alertBox(...WARN_TONE)}>
          <span>
            <strong>Instagram erişimi {endsOn(connection.accessExpiresAt)} sona eriyor.</strong> Yeniden bağlayarak uzatın.
          </span>
          {manager && (
            <button type="button" onClick={onConnect} aria-disabled={connecting} style={{ ...secondaryButton, flex: "none" }}>
              Yeniden bağla
            </button>
          )}
        </div>
      )}
    </div>
  );
}
