"use client";

import React, { useState } from "react";
import {
  PUBLICATION_REASON_MESSAGES,
  PUBLICATION_STATE_LABELS,
  type ContentChannel,
  type Publication,
} from "@bdm/shared";
import { secondaryButton, ui } from "../ui";

/* Spec 0023 R-8, R-9, AC-7, AC-8 (design `Share` B): one card per channel — its state, the live link,
   a fixed reason. A failed or expired channel can be retried; an unknown one only after the manager
   checked the channel (a checkbox) or is marked as published. Only the manager acts. */

const CHANNEL_LABELS: Record<ContentChannel, string> = { ig: "Instagram", fb: "Facebook sayfası" };
const COLORS = { publishing: "#A5B4FC", published: "#6EE7B7", failed: "#FCA5A5", unknown: "#FCD34D", expired: "#FCA5A5" } as const;

interface PublicationStatusProps {
  publications: Publication[];
  canAct: boolean;
  busy: boolean;
  onRetry: (channel: ContentChannel, confirmChecked: boolean) => void;
  onMarkPublished: (channel: ContentChannel) => void;
}

export function PublicationStatus({ publications, canAct, busy, onRetry, onMarkPublished }: PublicationStatusProps) {
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const publishing = publications.some((p) => p.state === "publishing");
  return (
    <section aria-labelledby="pub-title" data-testid="publication-status" style={{ display: "grid", gap: 12 }}>
      <h3 id="pub-title" style={{ margin: 0, fontSize: 18 }}>Paylaşım durumu</h3>
      {publishing && (
        <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Meta içeriği işliyor. Bu sayfa açık kaldıkça durum güncellenir.</p>
      )}
      {publications.map((p) => (
        <div key={p.channel} data-testid={`pub-${p.channel}`} style={{ display: "grid", gap: 8, padding: 16, borderRadius: 12, border: `1px solid ${ui.border}`, background: ui.panel }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <strong style={{ fontSize: 15 }}>{CHANNEL_LABELS[p.channel]}</strong>
            <span style={{ fontSize: 13, color: COLORS[p.state] }}>{PUBLICATION_STATE_LABELS[p.state]}</span>
          </div>
          {p.state === "published" && p.permalink && (
            <a href={p.permalink} target="_blank" rel="noopener noreferrer" style={{ fontSize: 13 }}>Yayını aç (yeni sekme)</a>
          )}
          {p.reason && <p style={{ margin: 0, fontSize: 13, color: "#D1D5DB" }}>{PUBLICATION_REASON_MESSAGES[p.reason] ?? "Paylaşım tamamlanamadı."}</p>}
          {canAct && (p.state === "failed" || p.state === "expired") && (
            <button type="button" style={{ ...secondaryButton, justifySelf: "start" }} disabled={busy} onClick={() => onRetry(p.channel, false)}>
              Yeniden dene
            </button>
          )}
          {canAct && p.state === "unknown" && (
            <div style={{ display: "grid", gap: 8 }}>
              <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13 }}>
                <input type="checkbox" checked={checked[p.channel] === true} style={{ width: 18, height: 18 }}
                  onChange={(e) => setChecked({ ...checked, [p.channel]: e.target.checked })} />
                Kanalda baktım, içerik yayında değil
              </label>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button type="button" style={secondaryButton} disabled={busy} onClick={() => onMarkPublished(p.channel)}>Paylaşıldı say</button>
                <button type="button" style={secondaryButton} disabled={busy || checked[p.channel] !== true} onClick={() => onRetry(p.channel, true)}>
                  Yeniden dene
                </button>
              </div>
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
