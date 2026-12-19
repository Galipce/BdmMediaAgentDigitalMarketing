"use client";

import React, { useEffect, useRef } from "react";
import { CONTENT_KIND_LABELS, type ContentChannel, type ContentKind } from "@bdm/shared";
import { primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0023 R-7, AC-6 (design `Share` A): the approval window — only the manager sees it. It shows the
   kind, channels, media and the exact final text that will be sent; confirming is the approval (BR-5).
   Esc and "Vazgeç" close it; focus starts on "Vazgeç" and returns to the opener (an alertdialog described by
   its warning, review round 1 L-3); after sharing the editor moves focus to its heading. */

const CHANNEL_LABELS: Record<ContentChannel, string> = { ig: "Instagram", fb: "Facebook sayfası" };

interface ShareDialogProps {
  kind: ContentKind;
  channels: { channel: ContentChannel; label: string | null }[];
  mediaNames: string[];
  text: string;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function ShareDialog({ kind, channels, mediaNames, text, busy, onCancel, onConfirm }: ShareDialogProps) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    cancelRef.current?.focus();
    return () => opener?.focus?.();
  }, []);
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && !busy) {
      e.stopPropagation();
      onCancel();
    }
  };
  return (
    <div role="alertdialog" aria-modal="true" aria-labelledby="share-title" aria-describedby="share-desc" data-testid="share-dialog" onKeyDown={onKey}
      style={{ display: "grid", gap: 16, padding: 24, borderRadius: 14, border: `1px solid ${ui.inputBorder}`, background: ui.surface, maxWidth: 640 }}>
      <h2 id="share-title" style={{ margin: 0, fontSize: 20 }}>Paylaşılsın mı?</h2>
      <p id="share-desc" style={{ margin: 0, fontSize: 14, color: "#D1D5DB" }}>Onayladığında içerik hemen yayımlanır ve artık değiştirilemez.</p>
      <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "110px minmax(0, 1fr)", gap: "10px 14px", fontSize: 14 }}>
        <dt style={{ color: ui.muted }}>Tür</dt>
        <dd style={{ margin: 0 }}>{CONTENT_KIND_LABELS[kind]} · {mediaNames.length} medya</dd>
        <dt style={{ color: ui.muted }}>Kanallar</dt>
        <dd style={{ margin: 0 }}>{channels.map((c) => `${CHANNEL_LABELS[c.channel]}${c.label ? ` ${c.label}` : ""}`).join(" · ")}</dd>
        <dt style={{ color: ui.muted }}>Medya</dt>
        <dd style={{ margin: 0 }}>{mediaNames.join(", ")}</dd>
        <dt style={{ color: ui.muted }}>Metin</dt>
        <dd data-testid="share-text" style={{ margin: 0, whiteSpace: "pre-wrap", lineHeight: 1.5, color: "#E5E7EB" }}>
          {text || "Hikâyede metin yoktur."}
        </dd>
      </dl>
      <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>
        Meta medyayı süreli bir bağlantıdan indirir; videonun işlenmesi birkaç dakika sürebilir. Paylaşım sürerken bu sayfayı kapatmayın.
      </p>
      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
        <button ref={cancelRef} type="button" style={secondaryButton} disabled={busy} onClick={onCancel}>Vazgeç</button>
        <button type="button" style={primaryButton} disabled={busy} aria-busy={busy} onClick={onConfirm}>
          {busy ? "Paylaşılıyor…" : "Onayla ve paylaş"}
        </button>
      </div>
    </div>
  );
}
