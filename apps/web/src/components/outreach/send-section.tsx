"use client";

import React, { useEffect, useRef, useState } from "react";
import { sendBlocker, type Draft, type GmailConnection } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { busyButton, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0014: "Gmail ile gönderim" under an approved e-mail draft (design `SendView`). Only a manager
   sends (R-4); the recipient is always the brand's saved e-mail; a confirmation shows the sender, the
   recipient and the subject (R-5). A send whose result is unknown (R-7a) is marked or sent again, the
   latter behind its own confirmation. The server decides every case; this only shows them. */

export type SendFailure = { code: string; message: string } | null;

interface SendSectionProps {
  draft: Draft;
  brandName: string;
  brandEmail: string;
  /** null while it loads or when it could not be read (`gmailFailed`) */
  gmail: GmailConnection | null;
  gmailFailed?: boolean;
  manager: boolean;
  busy: "send" | "mark" | null;
  failure: SendFailure;
  onSend: (force: boolean) => void;
  onMarkSent: () => void;
  onOpenGmail?: () => void;
  /** the send just finished here: the live region says so (AC-11) */
  justSent?: boolean;
}

const box = (bg: string, bd: string, fg: string): React.CSSProperties => ({
  padding: "12px 14px",
  borderRadius: 10,
  background: bg,
  border: `1px solid ${bd}`,
  color: fg,
  fontSize: 14,
  lineHeight: 1.55,
  display: "flex",
  flexDirection: "column",
  gap: 6,
});
const linkButton = (color: string): React.CSSProperties => ({
  alignSelf: "flex-start",
  minHeight: 44,
  padding: 0,
  border: 0,
  background: "transparent",
  color,
  font: "inherit",
  fontWeight: 600,
  textDecoration: "underline",
  textUnderlineOffset: 3,
  cursor: "pointer",
});

/** Outcomes that do not say whether the e-mail went (the server records them as unknown, R-7a). */
const UNSURE = ["GMAIL_SEND_UNKNOWN", "INTERNAL_ERROR"];

/** A modal with the focus kept among its enabled buttons; Esc closes it unless `locked`. */
function useDialog(open: boolean, locked: boolean, close: () => void) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const lockedRef = useRef(locked);
  lockedRef.current = locked;
  const closeRef = useRef(close);
  closeRef.current = close;
  useEffect(() => {
    if (!open) return;
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        if (!lockedRef.current) closeRef.current();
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
  }, [open]);
  return { cancelRef, confirmRef, dialogRef };
}

const overlay: React.CSSProperties = {
  position: "fixed",
  inset: 0,
  zIndex: 10,
  background: "rgba(3, 6, 15, 0.72)",
  display: "flex",
  alignItems: "flex-start",
  justifyContent: "center",
  padding: "200px 24px 24px",
  boxSizing: "border-box",
};
const dialogBox: React.CSSProperties = {
  width: "100%",
  maxWidth: 520,
  boxSizing: "border-box",
  padding: 28,
  borderRadius: 16,
  background: ui.surface,
  border: `1px solid ${ui.inputBorder}`,
  display: "flex",
  flexDirection: "column",
  gap: 16,
};

export function SendSection(props: SendSectionProps) {
  const { draft, gmail, manager, busy, failure } = props;
  const [dialog, setDialog] = useState<"send" | "resend" | null>(null);
  const openerRef = useRef<HTMLButtonElement | null>(null);
  const sendRef = useRef<HTMLButtonElement>(null);
  const resendRef = useRef<HTMLButtonElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const close = () => {
    const back = dialog === "resend" ? resendRef.current : sendRef.current;
    setDialog(null);
    setTimeout(() => (openerRef.current ?? back)?.focus(), 0);
  };
  const sendDialog = useDialog(dialog === "send", busy !== null, close);
  const resendDialog = useDialog(dialog === "resend", busy !== null, close);

  // a finished request closes the dialog it came from (busy went from a request back to none)
  const prevBusy = useRef(busy);
  useEffect(() => {
    if (prevBusy.current !== null && busy === null) {
      setDialog(null);
      // the button the focus was on may be gone (sent, marked): it goes to this section's heading,
      // whose live regions say what happened (review round 1 L-5)
      setTimeout(() => {
        const active = document.activeElement;
        if (!active || active === document.body || !active.isConnected) headingRef.current?.focus();
      }, 0);
    }
    prevBusy.current = busy;
  }, [busy]);

  if (draft.channel !== "email" || draft.status !== "approved") return null;

  const state = draft.sendState;
  const sent = state === "sent";
  const unknown = state === "unknown";
  const sending = busy === "send" || state === "sending";
  const blocker = sendBlocker({
    channel: draft.channel,
    status: draft.status,
    sendState: state,
    brandEmail: props.brandEmail,
    gmail: gmail?.status ?? "not_linked",
    manager,
  });
  // what stands in the way regardless of the role: shown to everyone, its links only to a manager
  // (review round 1 I-4)
  const obstacle = gmail === null && !manager ? null : sendBlocker({
    channel: draft.channel,
    status: draft.status,
    sendState: state,
    brandEmail: props.brandEmail,
    gmail: gmail?.status ?? "not_linked",
    manager: true,
  });
  const from = gmail?.address ? `${gmail.senderName} <${gmail.address}>` : null;
  const to = props.brandEmail.trim();
  // an unsure outcome is shown by the unknown/sending state itself; a server failure that left the
  // draft untouched is still a plain "Gönderilemedi" (review round 2 Low-1)
  const settled = !unknown && state !== "sending";
  const knownFailure = failure && (!UNSURE.includes(failure.code) || settled) ? failure : null;
  const showRoute = !sent && obstacle !== "not_linked" && from !== null;
  // a manager's controls wait for the connection; without it nothing is offered (no guessing)
  const gmailPending = manager && gmail === null && !sent && !unknown;

  return (
    <section aria-labelledby="sg-title" data-testid="send-section" style={{ padding: "16px 18px", borderRadius: 12, background: ui.bg, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 14 }}>
      <h3 ref={headingRef} id="sg-title" tabIndex={-1} style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>Gmail ile gönderim</h3>

      {showRoute && (
        <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "max-content 1fr", gap: "6px 14px", fontSize: 14, lineHeight: 1.5 }}>
          <dt style={{ color: ui.muted }}>Gönderen</dt>
          <dd style={{ margin: 0, minWidth: 0, overflowWrap: "anywhere" }}>{from}</dd>
          <dt style={{ color: ui.muted }}>Alıcı</dt>
          <dd style={{ margin: 0, minWidth: 0, overflowWrap: "anywhere", color: to ? ui.text : "#FCD34D" }}>{to || "kayıtlı değil"}</dd>
        </dl>
      )}

      <div role="alert" data-testid="send-alert" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {!sent && !unknown && obstacle === "broken" && (
          <div style={box(ui.errorBg, ui.errorBd, ui.errorFg)}>
            <strong style={{ color: "#FECACA" }}>Gmail bağlantısı koptu; Yönetici yeniden bağlamalı.</strong>
            <span>Taslak onaylı duruyor; bağlantı yenilenince buradan gönderebilirsiniz.</span>
            {manager && props.onOpenGmail && <button type="button" onClick={props.onOpenGmail} style={linkButton("#FECACA")}>Yeniden bağla</button>}
          </div>
        )}
        {knownFailure && (
          <div style={{ ...box(ui.errorBg, ui.errorBd, ui.errorFg), flexDirection: "row", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
            <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <strong style={{ color: "#FECACA" }}>Gönderilemedi.</strong>
              <span>{knownFailure.message}</span>
            </span>
            {manager && blocker === null && (
              <button type="button" onClick={() => props.onSend(false)} aria-disabled={sending} style={{ ...secondaryButton, borderColor: "#FCA5A5", color: "#FECACA" }}>Tekrar dene</button>
            )}
          </div>
        )}
        {unknown && (
          <div style={box("#2A1F08", "#92400E", "#FDE68A")}>
            <strong style={{ color: "#FCD34D" }}>Gönderim sonucu bilinmiyor.</strong>
            <span>Gmail'den kesin bir cevap alınamadı; e-posta gitmiş olabilir. Gmail'in Gönderilenler klasörünü kontrol edin.</span>
          </div>
        )}
      </div>

      {gmailPending && (
        <p data-testid="send-gmail-pending" style={{ margin: 0, fontSize: 14, color: props.gmailFailed ? ui.errorFg : ui.muted }}>
          {props.gmailFailed ? "Gmail bağlantısının durumu okunamadı. Sayfayı yenileyip tekrar deneyin." : "Gmail bağlantısı okunuyor…"}
        </p>
      )}
      {!gmailPending && !sent && !unknown && obstacle === "not_linked" && (
        <div style={box(ui.infoBg, ui.infoBd, ui.infoFg)}>
          <strong style={{ color: "#DBEAFE" }}>Gmail bağlı değil.</strong>
          <span>{manager ? "Onaylı e-postayı panelden göndermek için şirketin Gmail hesabını bağlayın. Bu arada metni kopyalayıp elle gönderebilirsiniz." : "Gmail'i bu şirketin Yöneticisi bağlar."}</span>
          {manager && props.onOpenGmail && <button type="button" onClick={props.onOpenGmail} style={linkButton("#C7D2FE")}>Gmail bağlantısına git</button>}
        </div>
      )}
      {!sent && !unknown && obstacle === "no_email" && (
        <div style={box("#2A1F08", "#92400E", "#FDE68A")}>
          <strong style={{ color: "#FCD34D" }}>Markanın e-postası kayıtlı değil.</strong>
          <span>Göndermek için {props.brandName} bilgilerine bir e-posta adresi ekleyin.</span>
        </div>
      )}

      {unknown && manager && (
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
          <button ref={resendRef} type="button" onClick={() => { openerRef.current = resendRef.current; setDialog("resend"); }} aria-disabled={busy !== null} style={secondaryButton}>Yine de gönder</button>
          <button type="button" onClick={() => busy === null && props.onMarkSent()} aria-disabled={busy !== null} aria-busy={busy === "mark"} style={busy === "mark" ? busyButton : primaryButton}>
            {busy === "mark" ? "Kaydediliyor…" : "Gönderildi olarak işaretle"}
          </button>
        </div>
      )}

      <p role="status" data-testid="send-status" style={{ margin: 0, fontSize: 14, color: "#C7D2FE" }}>
        {sending ? "E-posta gönderiliyor. Bu birkaç saniye sürebilir." : sent && props.justSent ? "E-posta gönderildi." : ""}
      </p>

      {sent && (
        <>
          <p data-testid="send-sent" style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: ui.infoFg }}>
            {draft.sentManually
              ? "Gönderim sonucu bilinmiyordu; Yönetici Gmail'in Gönderilenler klasörünü kontrol edip taslağı gönderildi olarak işaretledi. Panel yeniden göndermedi."
              : `${from ?? "Gmail"} → ${draft.sentTo ?? ""}`}
          </p>
          <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>Gönderilmiş taslak tekrar gönderilemez ve silinemez. Yeniden yazmak için çoğaltın; yeni taslak da onaydan geçer.</p>
        </>
      )}

      {!manager && !sent && obstacle !== "not_linked" && obstacle !== "broken" && obstacle !== "no_email" && (
        <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: "#D1D5DB" }}>Gönderimi bu şirketin Yöneticisi yapar.</p>
      )}

      {manager && !gmailPending && (blocker === null || state === "sending") && !knownFailure && (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Onaylanan metin düz metin olarak, değiştirilmeden gider.</p>
          <button
            ref={sendRef}
            type="button"
            onClick={() => {
              if (sending) return;
              openerRef.current = sendRef.current;
              setDialog("send");
            }}
            aria-disabled={sending}
            aria-busy={sending}
            style={sending ? busyButton : primaryButton}
          >
            {sending ? "Gönderiliyor…" : "Gmail ile gönder"}
          </button>
        </div>
      )}

      {dialog === "send" && (
        <div style={overlay}>
          <section ref={sendDialog.dialogRef} role="dialog" aria-modal="true" aria-labelledby="sx-title" aria-describedby="sx-desc" style={dialogBox}>
            <h2 id="sx-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Bu e-posta gönderilsin mi?</h2>
            <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "max-content 1fr", gap: "8px 14px", fontSize: 15, lineHeight: 1.5 }}>
              <dt style={{ color: ui.muted }}>Gönderen</dt>
              <dd style={{ margin: 0, minWidth: 0, overflowWrap: "anywhere" }}>{from}</dd>
              <dt style={{ color: ui.muted }}>Alıcı</dt>
              <dd style={{ margin: 0, minWidth: 0, overflowWrap: "anywhere" }}>{to}</dd>
              <dt style={{ color: ui.muted }}>Konu</dt>
              <dd style={{ margin: 0, minWidth: 0, overflowWrap: "anywhere" }}>{draft.subject}</dd>
            </dl>
            <p id="sx-desc" style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: "#D1D5DB" }}>Onaylanan metin değiştirilmeden gönderilir. Gönderilen e-posta geri alınamaz.</p>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
              <button ref={sendDialog.cancelRef} type="button" onClick={close} disabled={busy !== null} style={secondaryButton}>Vazgeç</button>
              <button ref={sendDialog.confirmRef} type="button" onClick={() => busy === null && props.onSend(false)} aria-disabled={busy !== null} aria-busy={sending} style={sending ? busyButton : primaryButton}>
                {sending ? "Gönderiliyor…" : "Gönder"}
              </button>
            </div>
          </section>
        </div>
      )}

      {dialog === "resend" && (
        <div style={overlay}>
          <section ref={resendDialog.dialogRef} role="alertdialog" aria-modal="true" aria-labelledby="sr-title" aria-describedby="sr-desc" style={{ ...dialogBox, maxWidth: 480 }}>
            <h2 id="sr-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Yine de gönderilsin mi?</h2>
            <p id="sr-desc" style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>
              Önceki deneme Gmail'den gitmiş olabilir. Yine de gönderirseniz {props.brandName} bu e-postayı iki kez alabilir. Önce Gmail'in Gönderilenler klasörünü kontrol edin.
            </p>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
              <button ref={resendDialog.cancelRef} type="button" onClick={close} disabled={busy !== null} style={secondaryButton}>Vazgeç</button>
              <button ref={resendDialog.confirmRef} type="button" onClick={() => busy === null && props.onSend(true)} aria-disabled={busy !== null} style={{ ...primaryButton, background: busy ? "#78350F" : "#B45309" }}>
                {busy === "send" ? "Gönderiliyor…" : "Yine de gönder"}
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}

/** The list chip and the draft's pill: the send state wins over "Onaylandı" (design `SendView`). */
export function sendTone(d: Pick<Draft, "status" | "sendState">): { label: string; bg: string; bd: string; fg: string } {
  if (d.sendState === "sent") return { label: "Gönderildi", bg: "#0F1D3A", bd: "#1E40AF", fg: "#BFDBFE" };
  if (d.sendState === "unknown") return { label: "Sonuç bilinmiyor", bg: "#2A1F08", bd: "#92400E", fg: "#FCD34D" };
  if (d.status === "approved") return { label: "Onaylandı", bg: "#062A1E", bd: "#047857", fg: "#6EE7B7" };
  return { label: "Taslak", bg: "#1F2937", bd: "#4B5563", fg: "#E5E7EB" };
}

type SentRecord = Pick<Draft, "sendState" | "sentBy" | "sentAt" | "sentTo" | "sentManually">;

/** The send record in parts: who and when (the list row), and the rest (review round 1 I-5). */
export function sentParts(d: SentRecord): { who: string; rest: string } | null {
  if (d.sendState !== "sent" || !d.sentBy || !d.sentAt) return null;
  const when = formatDateTime(d.sentAt);
  return d.sentManually
    ? { who: `Gönderildi olarak işaretleyen ${d.sentBy} · ${when}`, rest: `Alıcı ${d.sentTo ?? ""} · elle işaretlendi` }
    : { who: `Gönderen ${d.sentBy} · ${when}`, rest: `Alıcı ${d.sentTo ?? ""}` };
}

/** "Gönderen … · date · Alıcı …", or the manual mark (R-6, R-7a). */
export function sentLine(d: SentRecord): string | null {
  const parts = sentParts(d);
  return parts ? `${parts.who} · ${parts.rest}` : null;
}
