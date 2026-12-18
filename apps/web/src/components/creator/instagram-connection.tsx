"use client";

import React from "react";
import { instagramExpiryWarning, type InstagramConnection } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { secondaryButton, ui } from "../ui";

/* Spec 0018 R-4: the Instagram connection's state on Creator x Marka. Spec 0022 R-11 (design `States` 6):
   connecting, reconnecting and removing moved to Ayarlar › Bağlı hesaplar (the manager's); here every
   role sees the state, the account and the end warning, and the manager gets a way to Settings. */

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

const SETTINGS_NOTE = "Bağlantıyı bu şirketin Yöneticisi “Ayarlar › Bağlı hesaplar”da yönetir.";

interface InstagramStatusProps {
  connection: InstagramConnection;
  /** the manager (or the owner) reaches Settings; the others only read */
  manager: boolean;
  now: Date;
  onOpenSettings?: () => void;
}

/** A page-only Meta connection has no Instagram account (spec 0022): the analysis needs one. */
export function hasInstagram(connection: InstagramConnection): boolean {
  return connection.status !== "not_linked" && connection.username !== null;
}

export function InstagramStatus({ connection, manager, now, onOpenSettings }: InstagramStatusProps) {
  const settingsButton =
    manager && onOpenSettings ? (
      <button type="button" onClick={onOpenSettings} style={{ ...secondaryButton, flex: "none" }}>
        Ayarlar › Bağlı hesaplar
      </button>
    ) : null;
  return (
    <div data-testid="ig-connection" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div role="alert" data-testid="ig-alert" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {connection.status === "broken" && (
          <div style={alertBox(...ERROR_TONE)}>
            <span>
              <strong>Instagram bağlantısı koptu.</strong>{" "}
              {manager ? "Ayarlar › Bağlı hesaplar'dan yeniden bağlayın." : "Bu şirketin Yöneticisi yeniden bağlayabilir."}
            </span>
            {settingsButton}
          </div>
        )}
      </div>

      {!hasInstagram(connection) ? (
        <section aria-label="Instagram bağlantısı" style={{ padding: "20px 24px", borderRadius: 16, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>Instagram hesabı bağlı değil</h2>
            <p style={{ margin: 0, fontSize: 15, color: ui.muted }}>
              {manager ? "Hesabı “Ayarlar › Bağlı hesaplar”dan bağlayın; analiz bağlı hesabı okur." : "Hesabı bu şirketin Yöneticisi bağlayabilir."}
            </p>
          </div>
          {settingsButton}
        </section>
      ) : (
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
            <span style={{ fontSize: 13, color: ui.muted }}>{SETTINGS_NOTE}</span>
          </div>
          {connection.status === "linked" && settingsButton}
        </section>
      )}

      {instagramExpiryWarning(connection, now) && connection.accessExpiresAt && (
        <div role="status" data-testid="ig-expiry" style={alertBox(...WARN_TONE)}>
          <span>
            <strong>Instagram erişimi {endsOn(connection.accessExpiresAt)} sona eriyor.</strong> Yeniden bağlayarak uzatın.
          </span>
          {settingsButton}
        </div>
      )}
    </div>
  );
}
