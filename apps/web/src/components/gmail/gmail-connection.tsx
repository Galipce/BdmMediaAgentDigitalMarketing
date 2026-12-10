"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { GMAIL_STATUS_LABELS, type GmailConnection, type GmailReturn, type Workspace } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { gmailApi, goToGoogle, isGoogleConsentUrl, type GmailApi } from "../../lib/gmail-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, busyButton, card, dangerButton, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0014: "Gmail bağlantısı" of a creator workspace (design `GmailLink`), opened from the Markalar
   header. Only a manager (the owner included) connects, replaces and removes; everyone with a role sees
   the state (R-1, R-2, R-10). The server decides; no access information ever comes to the browser. */

interface GmailConnectionViewProps {
  workspace: Workspace;
  /** what the callback said when the panel was opened by it (AC-1) */
  returned?: GmailReturn | null;
  onBack: () => void;
  onDenied: () => void;
  /** the header's status chip follows the screen */
  onChanged?: (connection: GmailConnection) => void;
  api?: GmailApi;
  navigate?: (url: string) => void;
}

type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; connection: GmailConnection };

export const statusTone: Record<GmailConnection["status"], { bg: string; bd: string; fg: string }> = {
  linked: { bg: "#062A1E", bd: "#047857", fg: "#6EE7B7" },
  broken: { bg: "#2A1215", bd: "#7F1D1D", fg: "#FCA5A5" },
  not_linked: { bg: "#1F2937", bd: "#4B5563", fg: "#E5E7EB" },
};

export function StatusPill({ status }: { status: GmailConnection["status"] }) {
  const t = statusTone[status];
  return (
    <span data-testid="gmail-status" style={{ padding: "3px 10px", borderRadius: 999, background: t.bg, border: `1px solid ${t.bd}`, color: t.fg, fontSize: 12, fontWeight: 700, whiteSpace: "nowrap" }}>
      <span className="bdm-sr">Durum: </span>
      {GMAIL_STATUS_LABELS[status]}
    </span>
  );
}

const MailIcon = ({ color = "currentColor" }: { color?: string }) => (
  <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="4" width="20" height="16" rx="2" />
    <polyline points="22 6 12 13 2 6" />
  </svg>
);
export { MailIcon };

const note = (bg: string, bd: string, fg: string): React.CSSProperties => ({
  padding: "12px 14px",
  borderRadius: 10,
  background: bg,
  border: `1px solid ${bd}`,
  color: fg,
  fontSize: 14,
  lineHeight: 1.55,
  display: "flex",
  flexDirection: "column",
  gap: 4,
});

export function GmailConnectionView({ workspace, returned = null, onBack, onDenied, onChanged, api = gmailApi, navigate = goToGoogle }: GmailConnectionViewProps) {
  const ws = workspace.id;
  const manager = workspace.role === "manager";
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [connecting, setConnecting] = useState(false);
  const [notice, setNotice] = useState<GmailReturn | null>(returned);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [removed, setRemoved] = useState<{ revokeFailed: boolean } | null>(null);
  const removeRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const [refocus, setRefocus] = useState(0);
  // after the new screen is drawn: the opener if it is still there, else the card's title
  useEffect(() => {
    if (refocus > 0) (removeRef.current ?? titleRef.current)?.focus();
  }, [refocus]);
  const removingRef = useRef(removing);
  removingRef.current = removing;

  const ready = useCallback(
    (connection: GmailConnection) => {
      setLoad({ status: "ready", connection });
      onChanged?.(connection);
    },
    [onChanged],
  );

  const reload = useCallback(async () => {
    const res = await api.get(ws);
    if (res.ok) ready(res.data.connection);
    else if (isDenied(res)) onDenied();
    else setLoad({ status: "error", message: res.message });
  }, [api, ws, ready, onDenied]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const connect = async () => {
    if (connecting) return;
    setConnecting(true);
    setNotice(null);
    setRemoved(null);
    setError(null);
    const res = await api.connect(ws);
    if (res.ok && isGoogleConsentUrl(res.data.authorizationUrl)) {
      navigate(res.data.authorizationUrl);
      return; // the page leaves for Google; "Yönlendiriliyor…" stays until then
    }
    if (res.ok) {
      setConnecting(false);
      setError("Google izin ekranı açılamadı. Lütfen tekrar deneyin.");
      return;
    }
    setConnecting(false);
    if (isDenied(res)) onDenied();
    else setError(res.message);
  };

  const closeDialog = () => {
    setConfirming(false);
    setTimeout(() => removeRef.current?.focus(), 0);
  };

  const remove = async () => {
    if (removingRef.current) return;
    setRemoving(true);
    setError(null);
    const res = await api.remove(ws);
    setRemoving(false);
    setConfirming(false);
    if (res.ok) {
      ready(res.data.connection);
      setRemoved({ revokeFailed: res.data.revokeFailed });
      setNotice(null);
    } else if (isDenied(res)) onDenied();
    else setError(res.message);
    // the dialog is gone and so may be the button that opened it (review round 1 L-5)
    setRefocus((n) => n + 1);
  };

  // the modal keeps the focus among its enabled buttons; Esc closes it unless the removal is in flight
  useEffect(() => {
    if (!confirming) return;
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        if (!removingRef.current) closeDialog();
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
  }, [confirming]);

  const conn = load.status === "ready" ? load.connection : null;
  const hasAccount = conn !== null && conn.status !== "not_linked";
  const linked = conn?.status === "linked";
  const broken = conn?.status === "broken";

  return (
    <section data-testid="gmail-connection" aria-labelledby="gm-page-title" style={{ display: "flex", flexDirection: "column", gap: 24, textAlign: "left" }}>
      <button type="button" onClick={onBack} style={{ ...secondaryButton, border: 0, alignSelf: "flex-start", paddingLeft: 0, color: "#C7D2FE" }}>‹ Markalar</button>
      <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 720 }}>
        <h1 id="gm-page-title" style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>Gmail bağlantısı</h1>
        <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>
          {workspace.name} şirketinin markalara onaylı e-postaları gönderdiği hesap. Bağlantı şirkete aittir; yalnızca bu şirketin Yöneticisi kurar, değiştirir ve kaldırır.
        </p>
      </div>

      {load.status === "loading" && <p role="status" style={{ color: ui.muted }}>Gmail bağlantısı yükleniyor…</p>}
      {load.status === "error" && (
        <Alert tone="error" title="Gmail bağlantısı yüklenemedi." action={<button type="button" onClick={() => { setLoad({ status: "loading" }); void reload(); }} style={secondaryButton}>Tekrar dene</button>}>
          {load.message}
        </Alert>
      )}

      {conn && (
        <section aria-labelledby="gm-title" aria-busy={connecting || removing} style={{ ...card, maxWidth: 720, boxSizing: "border-box", display: "flex", flexDirection: "column", gap: 18 }}>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
            <h2 ref={titleRef} id="gm-title" tabIndex={-1} style={{ margin: 0, fontSize: 20, fontWeight: 700, display: "inline-flex", alignItems: "center", gap: 10 }}>
              <MailIcon color="#C7D2FE" />
              Şirketin Gmail hesabı
            </h2>
            <StatusPill status={conn.status} />
          </div>

          <div role="status" data-testid="gmail-live" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {connecting && <p style={{ ...note(ui.infoBg, ui.infoBd, ui.infoFg), margin: 0 }}>Google izin ekranına yönlendiriliyorsunuz…</p>}
            {notice === "connected" && linked && <p style={{ ...note("#062A1E", "#047857", "#A7F3D0"), margin: 0 }}>Gmail bağlandı.</p>}
            {removed && (
              <p style={{ ...note("#062A1E", "#047857", "#A7F3D0"), margin: 0 }}>
                Bağlantı kaldırıldı. Panelde saklanan erişim bilgisi silindi; gönderilmiş taslakların kaydı duruyor.
              </p>
            )}
          </div>
          <div role="alert" data-testid="gmail-alert" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(notice === "denied" || notice === "failed") && (
              <div style={note("#2A1F08", "#92400E", "#FDE68A")}>
                <strong style={{ color: "#FCD34D" }}>Bağlantı kurulmadı.</strong>
                <span>
                  {notice === "denied"
                    ? "Google izin ekranında izin verilmedi ya da pencere kapatıldı. Panelde hiçbir şey saklanmadı; tekrar deneyebilirsiniz."
                    : "Google bağlantısı tamamlanamadı. Panelde hiçbir şey saklanmadı; tekrar deneyebilirsiniz."}
                </span>
              </div>
            )}
            {broken && (
              <div style={note(ui.errorBg, ui.errorBd, ui.errorFg)}>
                <strong style={{ color: "#FECACA" }}>Gmail bağlantısı koptu; Yönetici yeniden bağlamalı.</strong>
                <span>Google erişimi reddetti: izin Google tarafında geri alınmış, parola değişmiş ya da test modundaki bağlantının süresi (yaklaşık 7 gün) dolmuş olabilir. Yeniden bağlanana kadar e-posta gönderilemez.</span>
              </div>
            )}
            {removed?.revokeFailed && (
              <div style={note("#2A1F08", "#92400E", "#FDE68A")}>
                <strong style={{ color: "#FCD34D" }}>Google'daki izin geri alınamadı.</strong>
                <span>Panel tarafı yine de silindi. İzni Google Hesabınızın güvenlik ayarlarındaki üçüncü taraf erişimi bölümünden de kaldırabilirsiniz.</span>
              </div>
            )}
            {error && <div style={note(ui.errorBg, ui.errorBd, ui.errorFg)}>{error}</div>}
          </div>

          {hasAccount && (
            <dl data-testid="gmail-facts" style={{ margin: 0, display: "flex", flexDirection: "column", borderRadius: 12, border: `1px solid ${ui.border}`, background: ui.bg }}>
              {[
                { k: "Adres", v: conn.address ?? "", extra: "" },
                { k: "Gönderen adı", v: conn.senderName, extra: " (şirket adı)" },
                { k: "İzin", v: "Yalnızca e-posta gönderme", extra: " · posta kutusu okunmaz" },
                {
                  k: "Bağlayan",
                  v: `${conn.linkedBy ?? ""}${conn.linkedAt ? ` · ${formatDateTime(conn.linkedAt)}` : ""}`,
                  extra: conn.linkedByActive ? "" : " · artık bu şirkette değil; bağlantı şirkete ait olduğu için duruyor",
                },
              ].map((f, i) => (
                <div key={f.k} style={{ display: "flex", flexWrap: "wrap", gap: "4px 16px", padding: "12px 16px", borderTop: i === 0 ? "none" : `1px solid ${ui.border}` }}>
                  <dt style={{ flex: "0 0 140px", fontSize: 14, color: ui.muted }}>{f.k}</dt>
                  <dd style={{ margin: 0, flex: "1 1 240px", minWidth: 0, fontSize: 15, lineHeight: 1.5, overflowWrap: "anywhere" }}>
                    {f.v}
                    <span style={{ color: ui.muted }}>{f.extra}</span>
                  </dd>
                </div>
              ))}
            </dl>
          )}

          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.6, color: "#D1D5DB" }}>
            {hasAccount
              ? manager
                ? "Başka bir hesap bağlarsanız eskisinin yerini alır. Bağlantı şirkete aittir; bağlayan üye şirketten ayrılsa ya da rolü değişse de kalır."
                : "Bağlantıyı bu şirketin Yöneticisi yönetir. Onaylı e-posta taslaklarını Yönetici bu hesaptan gönderir."
              : manager
                ? `Gmail'i bağladığınızda onaylı e-posta taslakları bu hesaptan, gönderen adı "${conn.senderName}" ile markanın kayıtlı e-postasına gider.`
                : "Gmail'i bu şirketin Yöneticisi bağlar. Bağlanana kadar onaylı taslaklar kopyalanıp elle gönderilir."}
          </p>

          {manager && !hasAccount && (
            <div style={{ ...note(ui.infoBg, ui.infoBd, ui.infoFg), display: "block" }}>
              İstenen izin yalnızca "bu hesap adına e-posta gönder"dir. Panel posta kutunuzu okumaz ve Gmail parolanızı istemez; izin Google'ın kendi ekranında verilir.
            </div>
          )}

          {manager && (
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 12 }}>
              {hasAccount && (
                <button ref={removeRef} type="button" onClick={() => setConfirming(true)} disabled={connecting} style={dangerButton}>
                  Bağlantıyı kaldır
                </button>
              )}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginLeft: "auto" }}>
                {linked && (
                  <button type="button" onClick={() => void connect()} aria-disabled={connecting} style={secondaryButton}>
                    Başka hesap bağla
                  </button>
                )}
                {!linked && (
                  <button type="button" onClick={() => void connect()} aria-disabled={connecting} aria-busy={connecting} style={connecting ? busyButton : primaryButton}>
                    {connecting ? "Yönlendiriliyor…" : broken ? "Yeniden bağla" : "Gmail'i bağla"}
                  </button>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      {confirming && conn && (
        <div style={{ position: "fixed", inset: 0, zIndex: 10, background: "rgba(3, 6, 15, 0.72)", display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "200px 24px 24px", boxSizing: "border-box" }}>
          <section ref={dialogRef} role="alertdialog" aria-modal="true" aria-labelledby="gx-title" aria-describedby="gx-desc" style={{ width: "100%", maxWidth: 480, boxSizing: "border-box", padding: 28, borderRadius: 16, background: ui.surface, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 16 }}>
            <h2 id="gx-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Gmail bağlantısı kaldırılsın mı?</h2>
            <p id="gx-desc" style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>
              {conn.address} için panelde saklanan erişim bilgisi hemen silinir ve Google'daki izin geri alınır. Gönderilmiş taslakların kaydı kalır. Yeniden göndermek için Gmail'i tekrar bağlamanız gerekir.
            </p>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
              <button ref={cancelRef} type="button" onClick={closeDialog} disabled={removing} style={secondaryButton}>Vazgeç</button>
              <button ref={confirmRef} type="button" onClick={() => void remove()} aria-disabled={removing} style={{ ...primaryButton, background: removing ? "#7F1D1D" : "#B91C1C" }}>
                {removing ? "Kaldırılıyor…" : "Bağlantıyı kaldır"}
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
