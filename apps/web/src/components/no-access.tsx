import React from "react";
import { card, ui } from "./briefs/status-badge";

/** Spec 0010 R-7 / G-7: a member with no role in any workspace sees only this, no tab. */
export function NoAccess({ organization }: { organization?: string | null }) {
  return (
    <section data-testid="no-access" aria-labelledby="na-title" style={{ ...card, maxWidth: 560, margin: "48px auto", display: "grid", gap: 8 }}>
      <h1 id="na-title" style={{ margin: 0, fontSize: 22 }}>Henüz bir şirkete erişimin yok</h1>
      <p style={{ margin: 0, color: ui.muted, fontSize: 15, lineHeight: 1.6 }}>
        {organization ? `${organization} organizasyonunun üyesisin` : "Organizasyonun üyesisin"}, ama hiçbir şirkette
        rolün yok. Organizasyon sahibi seni bir şirkete eklediğinde o şirket burada açılır.
      </p>
    </section>
  );
}

/** Spec 0010 UX: a screen a role does not reach looks exactly like "not found". */
export function NotFound() {
  return (
    <section data-testid="not-found" aria-labelledby="nf-title" style={{ ...card, maxWidth: 560, margin: "48px auto", display: "grid", gap: 8 }}>
      <h1 id="nf-title" style={{ margin: 0, fontSize: 22 }}>Sayfa bulunamadı</h1>
      <p style={{ margin: 0, color: ui.muted, fontSize: 15 }}>Aradığın sayfa yok ya da kaldırılmış.</p>
    </section>
  );
}
