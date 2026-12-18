"use client";

import React, { useEffect, useRef } from "react";
import { primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0018 R-2, R-5: removing the Instagram connection (design `CxmDisconnect`). The focus stays
   among the dialog's enabled buttons; Esc closes it unless the removal is in flight (B-037 lesson). */

interface DisconnectDialogProps {
  username: string;
  removing: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function DisconnectDialog({ username, removing, onCancel, onConfirm }: DisconnectDialogProps) {
  const dialogRef = useRef<HTMLElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const removingRef = useRef(removing);
  removingRef.current = removing;
  const cancelFn = useRef(onCancel);
  cancelFn.current = onCancel;

  useEffect(() => {
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        if (!removingRef.current) cancelFn.current();
        return;
      }
      if (e.key !== "Tab") return;
      const targets = [cancelRef.current, confirmRef.current].filter((b): b is HTMLButtonElement => Boolean(b) && !b!.disabled);
      if (targets.length === 0) return;
      const first = targets[0];
      const last = targets[targets.length - 1];
      const active = document.activeElement;
      const inside = dialogRef.current?.contains(active) ?? false;
      if (!inside || (e.shiftKey && active === first) || (!e.shiftKey && active === last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 10, background: "rgba(3, 6, 15, 0.72)", display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "200px 24px 24px", boxSizing: "border-box" }}>
      <section ref={dialogRef} role="alertdialog" aria-modal="true" aria-labelledby="igx-title" aria-describedby="igx-desc" data-testid="ig-disconnect" style={{ width: "100%", maxWidth: 500, boxSizing: "border-box", padding: 28, borderRadius: 16, background: ui.surface, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 16 }}>
        <h2 id="igx-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Instagram bağlantısı kaldırılsın mı?</h2>
        <p id="igx-desc" style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>
          @{username} bağlantısı ve creator analizi kalıcı olarak silinir. Meta&apos;daki erişimi Meta işletme ayarlarından ayrıca kaldırın. Yeniden bağlayıp yeni bir analiz başlatabilirsiniz.
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
          <button ref={cancelRef} type="button" onClick={onCancel} disabled={removing} style={secondaryButton}>Vazgeç</button>
          <button ref={confirmRef} type="button" onClick={onConfirm} aria-disabled={removing} style={{ ...primaryButton, background: removing ? "#7F1D1D" : "#B91C1C" }}>
            {removing ? "Kaldırılıyor…" : "Bağlantıyı kaldır"}
          </button>
        </div>
      </section>
    </div>
  );
}
