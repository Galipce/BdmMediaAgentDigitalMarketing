"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { instagramExpiryWarning, type InstagramConnection, type InstagramReturn, type Workspace } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { goToInstagram, instagramApi, isInstagramConsentUrl, type InstagramApi } from "../../lib/creator-client";
import { isDenied } from "../../lib/workspaces-client";
import { ERROR_TONE, NOTE_TONE, WARN_TONE, alertBox } from "../creator/instagram-connection";
import { busyButton, primaryButton, secondaryButton, ui } from "../ui";
import { DisconnectDialog } from "./disconnect-dialog";

/* Spec 0022 R-1–R-12: Ayarlar › Bağlı hesaplar — the company's Meta connection (designs `Main`,
   `Connected`, `States`, `Errors`, `Phone`). Only the manager reaches Settings (0011), so every control
   here is the manager's; the server decides every rule. The follower counts are read when the screen
   opens and never kept (R-7). */

const COUNT = new Intl.NumberFormat("tr-TR");
const DAY_MS = 24 * 60 * 60 * 1000;

const RETURN_TEXT: Record<Exclude<InstagramReturn, "connected" | "denied">, { title: string; body: string }> = {
  not_professional: {
    title: "Instagram hesabı profesyonel değil.",
    body: "Instagram uygulamasından profesyonel hesaba geçip yeniden deneyin.",
  },
  many_accounts: {
    title: "Birden fazla hesap ya da sayfa seçildi.",
    body: "Meta ekranında yalnızca bir Instagram hesabı ve bir Facebook sayfası seçin.",
  },
  none_selected: { title: "Hesap ya da sayfa seçilmedi.", body: "Meta ekranında en az birini seçin." },
  account_elsewhere: {
    title: "Bu hesap başka bir şirkete bağlı.",
    body: "Bir hesap ya da sayfa panelde yalnızca bir şirkete bağlanabilir.",
  },
  missing_permission: {
    title: "Gerekli izin verilmedi.",
    body: "Meta ekranında istenen okuma izinlerini onaylayıp yeniden deneyin.",
  },
  permission_not_allowed: {
    title: "İzin listesi dışında izin verildi.",
    body: "Meta yapılandırması paylaşım, yorum, mesaj ya da reklam izni içeriyor; bağlantı kaydedilmedi.",
  },
  busy: { title: "Meta şu an yanıt vermiyor.", body: "Biraz sonra yeniden deneyin." },
  failed: { title: "Meta bağlantısı tamamlanamadı.", body: "Panelde hiçbir şey saklanmadı; yeniden deneyebilirsiniz." },
};

const tile: React.CSSProperties = {
  padding: "14px 18px",
  borderRadius: 12,
  border: `1px solid ${ui.border}`,
  background: ui.panel,
  display: "flex",
  flexDirection: "column",
  gap: 4,
  minWidth: 0,
};

function followersText(value: number | null | undefined): string {
  return `${typeof value === "number" ? COUNT.format(value) : "—"} takipçi`;
}

/** "5 gün sonra" — whole days left, at least 1 (the warning shows under 10). */
export function daysLeft(iso: string, now: Date): number {
  return Math.max(1, Math.ceil((Date.parse(iso) - now.getTime()) / DAY_MS));
}

interface MetaConnectionProps {
  workspace: Workspace;
  /** what Meta's return said when the panel was opened by it (AC-1) */
  returned?: InstagramReturn | null;
  /** the result has been shown; it is not said again on the next visit (0018 review L-2) */
  onReturnShown?: () => void;
  onDenied: () => void;
  api?: InstagramApi;
  navigate?: (url: string) => void;
  now?: () => Date;
}

type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: InstagramConnection };

export function MetaConnection({
  workspace,
  returned = null,
  onReturnShown,
  onDenied,
  api = instagramApi,
  navigate = goToInstagram,
  now = () => new Date(),
}: MetaConnectionProps) {
  const ws = workspace.id;
  const creator = workspace.kind === "creator";
  const [conn, setConn] = useState<Load>({ status: "loading" });
  const [notice, setNotice] = useState<InstagramReturn | null>(returned);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [removed, setRemoved] = useState(false);
  const removeRef = useRef<HTMLButtonElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const removingRef = useRef(false);
  const [refocus, setRefocus] = useState(0);
  useEffect(() => {
    if (returned) onReturnShown?.();
  }, [returned, onReturnShown]);
  useEffect(() => {
    if (refocus > 0) (removeRef.current ?? titleRef.current)?.focus();
  }, [refocus]);

  const load = useCallback(async () => {
    const res = await api.get(ws, { counts: true });
    if (res.ok) setConn({ status: "ready", value: res.data.connection });
    else if (isDenied(res)) onDenied();
    else setConn({ status: "error", message: res.message });
  }, [api, ws, onDenied]);

  useEffect(() => {
    void load();
  }, [load]);

  const connect = async () => {
    if (connecting) return;
    setConnecting(true);
    setNotice(null);
    setRemoved(false);
    setError(null);
    const res = await api.connect(ws);
    if (res.ok && isInstagramConsentUrl(res.data.authorizationUrl)) {
      navigate(res.data.authorizationUrl);
      return; // the page leaves for Meta; "Yönlendiriliyor…" stays until then
    }
    setConnecting(false);
    if (res.ok) setError("Meta giriş ekranı açılamadı. Lütfen yeniden deneyin.");
    else if (isDenied(res)) onDenied();
    else setError(res.message);
  };

  const remove = async () => {
    if (removingRef.current) return;
    removingRef.current = true;
    setRemoving(true);
    setError(null);
    const res = await api.remove(ws);
    removingRef.current = false;
    setRemoving(false);
    setConfirming(false);
    if (res.ok) {
      setConn({ status: "ready", value: res.data.connection });
      setNotice(null);
      setRemoved(true);
    } else if (isDenied(res)) onDenied();
    else setError(res.message);
    setRefocus((n) => n + 1);
  };

  const connection = conn.status === "ready" ? conn.value : null;
  const linked = connection !== null && connection.status !== "not_linked";
  const failure = notice && notice !== "connected" && notice !== "denied" ? RETURN_TEXT[notice] : null;
  const what = connection
    ? [connection.username ? `@${connection.username}` : null, connection.pageName].filter(Boolean).join(" ve ")
    : "";
  const connectButton = (label: string, primary = true) => (
    <button
      type="button"
      onClick={() => void connect()}
      aria-disabled={connecting}
      aria-busy={connecting}
      style={{ ...(connecting ? busyButton : primary ? primaryButton : secondaryButton), flex: "none" }}
    >
      {connecting ? "Yönlendiriliyor…" : label}
    </button>
  );

  return (
    <section data-testid="meta-connection" aria-labelledby="meta-title" style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 880, width: "100%" }}>
      <style>{`.meta-tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
@media (max-width: 640px){.meta-tiles{grid-template-columns:minmax(0,1fr)}}
[data-testid="meta-connection"] button:focus-visible{outline:3px solid #A5B4FC;outline-offset:2px}`}</style>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <h2 ref={titleRef} id="meta-title" tabIndex={-1} style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>Bağlı hesaplar</h2>
        <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>{workspace.name} · Instagram hesabı ve Facebook sayfası</p>
      </div>

      <div role="status" data-testid="meta-live" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {connecting && <p style={{ ...alertBox(ui.infoBg, ui.infoBd, ui.infoFg), margin: 0 }}>Meta giriş ekranına yönlendiriliyorsunuz…</p>}
        {notice === "connected" && linked && <p style={{ ...alertBox("#062A1E", "#047857", "#A7F3D0"), margin: 0 }}>Meta hesabı bağlandı.</p>}
        {notice === "denied" && (
          <p style={{ ...alertBox(...NOTE_TONE), margin: 0 }}>
            <span><strong style={{ color: ui.text }}>Girişten vazgeçildi;</strong> hiçbir şey kaydedilmedi.</span>
          </p>
        )}
        {removed && <p style={{ ...alertBox("#062A1E", "#047857", "#A7F3D0"), margin: 0 }}>Meta bağlantısı silindi.</p>}
        {conn.status === "loading" && <p style={{ margin: 0, color: ui.muted }}>Bağlı hesaplar yükleniyor…</p>}
      </div>

      <div role="alert" data-testid="meta-alert" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {failure && (
          <div style={alertBox(...ERROR_TONE)}>
            <span><strong>{failure.title}</strong> {failure.body}</span>
            {connectButton("Yeniden dene")}
          </div>
        )}
        {connection?.status === "broken" && (
          <div style={alertBox(...ERROR_TONE)}>
            <span><strong>Meta bağlantısı koptu.</strong> Erişim süresi doldu ya da izin Meta&apos;dan geri alındı.</span>
            {connectButton("Yeniden bağla")}
          </div>
        )}
        {conn.status === "error" && (
          <div style={alertBox(...ERROR_TONE)}>
            <span><strong>Bağlı hesaplar yüklenemedi.</strong> {conn.message}</span>
            <button type="button" onClick={() => { setConn({ status: "loading" }); void load(); }} style={{ ...secondaryButton, flex: "none" }}>Yeniden dene</button>
          </div>
        )}
        {error && <div style={alertBox(...ERROR_TONE)}>{error}</div>}
      </div>

      {connection?.status === "not_linked" && (
        <section aria-labelledby="meta-connect-title" style={{ padding: "20px 24px", borderRadius: 16, border: `1px solid ${ui.border}`, background: ui.surface, display: "flex", flexDirection: "column", gap: 12 }}>
          <h3 id="meta-connect-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Meta hesabını bağlayın</h3>
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: "#D1D5DB" }}>
            Meta ekranında şirketin Instagram hesabını ve Facebook sayfasını seçin; ikisinden biri de yeter. Panel yalnızca okuma izni ister:
          </p>
          <ul style={{ margin: 0, paddingLeft: 20, fontSize: 15, lineHeight: 1.6, color: "#D1D5DB" }}>
            <li>Instagram profilini, gönderileri ve istatistikleri okuma</li>
            <li>Facebook sayfalarını listeleme ve sayfanın temel bilgisini okuma</li>
          </ul>
          <p style={{ margin: 0, fontSize: 14, lineHeight: 1.5, color: ui.muted }}>
            Paylaşım, yorum, mesaj ve reklam izni istenmez. Instagram&apos;da yalnızca profesyonel hesap bağlanır.
          </p>
          <div>{connectButton("Meta hesabını bağla")}</div>
        </section>
      )}

      {connection && linked && (
        <section aria-label="Meta bağlantısı" style={{ padding: "20px 24px", borderRadius: 16, border: `1px solid ${ui.border}`, background: ui.surface, display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <h3 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Meta</h3>
              <span data-testid="meta-status" style={connection.status === "linked" ? { padding: "3px 10px", borderRadius: 999, background: "#052E1C", border: "1px solid #166534", color: "#86EFAC", fontSize: 12, fontWeight: 600 } : { padding: "3px 10px", borderRadius: 999, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 12, fontWeight: 600 }}>
                <span className="bdm-sr">Durum: </span>
                {connection.status === "linked" ? "Bağlı" : "Bağlantı koptu"}
              </span>
            </div>
            <button ref={removeRef} type="button" onClick={() => setConfirming(true)} disabled={connecting} style={{ ...secondaryButton, flex: "none", borderColor: "#7F1D1D", color: "#FCA5A5" }}>
              Kaldır
            </button>
          </div>
          <div className="meta-tiles">
            <div data-testid="meta-instagram" style={connection.username ? tile : { ...tile, border: `1px dashed ${ui.inputBorder}`, gap: 8, alignItems: "flex-start" }}>
              <span style={{ fontSize: 13, color: ui.muted }}>Instagram</span>
              {connection.username ? (
                <>
                  <span style={{ fontSize: 17, fontWeight: 700, overflowWrap: "anywhere" }}>@{connection.username}</span>
                  <span style={{ fontSize: 14, color: "#D1D5DB" }}>{followersText(connection.followers?.instagram)}</span>
                </>
              ) : (
                <>
                  <span style={{ fontSize: 14, lineHeight: 1.45, color: "#D1D5DB" }}>Bağlı değil. Eklemek için Meta hesabını yeniden bağlayın.</span>
                  {connectButton("Yeniden bağla")}
                </>
              )}
            </div>
            <div data-testid="meta-page" style={connection.pageName ? tile : { ...tile, border: `1px dashed ${ui.inputBorder}`, gap: 8, alignItems: "flex-start" }}>
              <span style={{ fontSize: 13, color: ui.muted }}>Facebook sayfası</span>
              {connection.pageName ? (
                <>
                  <span style={{ fontSize: 17, fontWeight: 700, overflowWrap: "anywhere" }}>{connection.pageName}</span>
                  <span style={{ fontSize: 14, color: "#D1D5DB" }}>{followersText(connection.followers?.page)}</span>
                </>
              ) : (
                <>
                  <span style={{ fontSize: 14, lineHeight: 1.45, color: "#D1D5DB" }}>Bağlı değil. Eklemek için Meta hesabını yeniden bağlayın.</span>
                  {connectButton("Yeniden bağla")}
                </>
              )}
            </div>
          </div>
          {connection.countsUnavailable && (
            <p role="status" data-testid="meta-counts" style={{ margin: 0, fontSize: 14, color: ui.muted }}>
              Meta&apos;ya şu an ulaşılamıyor; takipçi sayıları gösterilemiyor. Bağlantı etkilenmedi.
            </p>
          )}
          <span style={{ fontSize: 13, color: ui.muted }}>
            Bağlayan: {connection.linkedBy}
            {connection.linkedAt ? ` · ${formatDateTime(connection.linkedAt)}` : ""}
            {connection.linkedByActive ? "" : " · artık bu şirkette değil"}
          </span>
        </section>
      )}

      {connection && instagramExpiryWarning(connection, now()) && connection.accessExpiresAt && (
        <div role="status" data-testid="meta-expiry" style={alertBox(...WARN_TONE)}>
          <span>
            <strong>Meta erişimi {daysLeft(connection.accessExpiresAt, now())} gün sonra sona eriyor.</strong> Süre dolmadan yeniden bağlayın.
          </span>
          {connectButton("Yeniden bağla")}
        </div>
      )}

      {confirming && connection && linked && (
        <DisconnectDialog
          what={what}
          creator={creator}
          removing={removing}
          onCancel={() => {
            setConfirming(false);
            setRefocus((n) => n + 1);
          }}
          onConfirm={() => void remove()}
        />
      )}
    </section>
  );
}
