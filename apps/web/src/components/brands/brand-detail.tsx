"use client";

import React, { useEffect, useRef, useState } from "react";
import { BRAND_PROFILE_FIELDS, BRAND_PROFILE_LABELS, BRAND_STAGES, BRAND_STAGE_LABELS, type Brand, type BrandEvent, type BrandStage } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { Alert, busyButton, card, dangerButton, inputStyle, primaryButton, secondaryButton, ui } from "../ui";
import { StageBadge } from "./stage-badge";

/* Spec 0012: one brand (design `BrandDetailView`): its details, the stage change (editors and managers),
   the stage history newest first (R-4) and the permanent delete (managers, R-7). Spec 0015: the brand's
   contacts come first (design `BrandContactsView`); the e-mail line of "Bilgiler" is gone. Spec 0019:
   "Bilgiler" shows product/service, target audience and tone (design `Main`); every role reads them. */

interface BrandDetailProps {
  brand: Brand;
  history: BrandEvent[];
  canWrite: boolean;
  canDelete: boolean;
  savingStage: boolean;
  /** R-9: someone changed the stage since this page was read */
  stageConflict: BrandStage | null;
  deleting: boolean;
  error: string | null;
  onBack: () => void;
  onEdit: () => void;
  /** spec 0013: the brand's AI outreach drafts (every role reads them) */
  onOutreach?: () => void;
  onStage: (to: BrandStage) => void;
  onDelete: () => void;
  /** spec 0015: the "İletişim kişileri" section */
  contactsSlot?: React.ReactNode;
  /** spec 0019: the "İş birliği önerisi" section, under "Bilgiler" (design `Main`) */
  proposalSlot?: React.ReactNode;
}

const link = { color: "#C7D2FE", textUnderlineOffset: 3 } as const;
const external = { target: "_blank", rel: "noopener noreferrer" } as const;

export function historyLine(e: BrandEvent): string {
  return e.from === null
    ? `Eklendi · ${BRAND_STAGE_LABELS[e.to]}`
    : `${BRAND_STAGE_LABELS[e.from]} → ${BRAND_STAGE_LABELS[e.to]}`;
}

export function BrandDetail(props: BrandDetailProps) {
  const { brand, history, canWrite, canDelete, savingStage, stageConflict, deleting, error } = props;
  const [choice, setChoice] = useState<BrandStage>(brand.stage);
  const [confirming, setConfirming] = useState(false);
  const deleteRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);

  // a new stage from the server (saved, or someone else's) becomes the starting choice
  useEffect(() => setChoice(brand.stage), [brand.stage]);

  const closeDialog = () => {
    setConfirming(false);
    setTimeout(() => deleteRef.current?.focus(), 0);
  };

  // Verify round 1 G-2: the modal keeps the focus — Tab cycles between its two buttons, and Esc closes
  // it wherever the focus is (listened on the document, not only inside the dialog).
  useEffect(() => {
    if (!confirming) return;
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        closeDialog();
        return;
      }
      if (e.key !== "Tab") return;
      const first = cancelRef.current;
      const last = confirmRef.current;
      const active = document.activeElement;
      const inside = dialogRef.current?.contains(active) ?? false;
      if (!inside || (e.shiftKey && active === first) || (!e.shiftKey && active === last)) {
        e.preventDefault();
        (e.shiftKey ? last : first)?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [confirming]); // closeDialog only touches state setters and refs

  const value = (v: string) => (v ? v : <span style={{ color: ui.muted }}>—</span>);

  return (
    <section data-testid="brand-detail" aria-labelledby="bd-title" style={{ position: "relative", display: "flex", flexDirection: "column", gap: 24, textAlign: "left" }}>
      <button type="button" onClick={props.onBack} style={{ ...secondaryButton, border: 0, alignSelf: "flex-start", paddingLeft: 0, color: "#C7D2FE" }}>
        ‹ Markalara dön
      </button>

      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", justifyContent: "space-between", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, minWidth: 0, flex: "1 1 320px" }}>
          <h2 id="bd-title" style={{ margin: 0, fontSize: 28, fontWeight: 700 }}>{brand.name}</h2>
          <span style={{ alignSelf: "flex-start" }}><StageBadge stage={brand.stage} srPrefix="Aşama: " /></span>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
          {props.onOutreach && <button type="button" onClick={props.onOutreach} style={secondaryButton}>İletişim taslakları</button>}
          {canWrite && <button type="button" onClick={props.onEdit} style={secondaryButton}>Düzenle</button>}
          {canDelete && (
            <button ref={deleteRef} type="button" onClick={() => setConfirming(true)} style={dangerButton}>Markayı sil</button>
          )}
        </div>
      </div>

      {error && <Alert tone="error" title={error} />}

      {props.contactsSlot}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 380px), 1fr))", gap: 20, alignItems: "start" }}>
        <section aria-labelledby="bd-info" style={{ ...card, display: "flex", flexDirection: "column", gap: 16 }}>
          <h3 id="bd-info" style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Bilgiler</h3>
          <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "minmax(0, 120px) minmax(0, 1fr)", gap: "12px 16px", fontSize: 15, lineHeight: 1.5 }}>
            <dt style={{ color: ui.muted }}>Instagram</dt>
            <dd style={{ margin: 0 }}>
              {brand.instagram ? (
                <a href={`https://www.instagram.com/${encodeURIComponent(brand.instagram)}`} {...external} style={link}>@{brand.instagram}</a>
              ) : value("")}
            </dd>
            <dt style={{ color: ui.muted }}>Web sitesi</dt>
            <dd style={{ margin: 0, overflowWrap: "anywhere" }}>
              {brand.website ? (
                <a href={brand.website} {...external} style={link}>{brand.website.replace(/^https?:\/\//i, "")}</a>
              ) : value("")}
            </dd>
            <dt style={{ color: ui.muted }}>Kategori</dt>
            <dd style={{ margin: 0 }}>{value(brand.category)}</dd>
            <dt style={{ color: ui.muted }}>Not</dt>
            <dd style={{ margin: 0, whiteSpace: "pre-line" }}>{value(brand.note)}</dd>
            {BRAND_PROFILE_FIELDS.map((f) => (
              <React.Fragment key={f}>
                <dt style={{ color: ui.muted }}>{BRAND_PROFILE_LABELS[f]}</dt>
                <dd style={{ margin: 0, whiteSpace: "pre-line", overflowWrap: "anywhere" }}>{value(brand[f])}</dd>
              </React.Fragment>
            ))}
          </dl>
        </section>

        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {canWrite && (
            <form
              aria-labelledby="bd-stage"
              aria-busy={savingStage}
              onSubmit={(e) => {
                e.preventDefault();
                if (!savingStage) props.onStage(choice);
              }}
              style={{ ...card, display: "flex", flexDirection: "column", gap: 12 }}
            >
              <h3 id="bd-stage" style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Aşamayı değiştir</h3>
              <div role="alert" data-testid="stage-conflict">
                {stageConflict && (
                  <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>
                    Aşama değişmedi: marka bu arada başka bir üye tarafından güncellendi. Güncel aşama: {BRAND_STAGE_LABELS[stageConflict]}.
                  </div>
                )}
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 12 }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, flex: "1 1 200px" }}>
                  <label htmlFor="bd-stage-select" style={{ fontSize: 14, fontWeight: 600 }}>Yeni aşama</label>
                  <select id="bd-stage-select" value={choice} onChange={(e) => setChoice(e.target.value as BrandStage)} disabled={savingStage} style={inputStyle(false)}>
                    {BRAND_STAGES.map((s) => (
                      <option key={s} value={s}>{BRAND_STAGE_LABELS[s]}</option>
                    ))}
                  </select>
                </div>
                <button type="submit" aria-disabled={savingStage} style={savingStage ? busyButton : primaryButton}>
                  {savingStage ? "Kaydediliyor…" : "Aşamayı kaydet"}
                </button>
              </div>
            </form>
          )}

          <section aria-labelledby="bd-history" style={{ ...card, display: "flex", flexDirection: "column", gap: 14 }}>
            <h3 id="bd-history" style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>Aşama geçmişi</h3>
            <ol data-testid="brand-history" style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {history.map((e, i) => (
                <li key={e.id} style={{ display: "flex", gap: 12, padding: "10px 0", borderTop: i === 0 ? "none" : `1px solid ${ui.border}` }}>
                  <span aria-hidden="true" style={{ flex: "none", marginTop: 7, width: 8, height: 8, borderRadius: 999, background: "#6366F1" }} />
                  <span style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 14, lineHeight: 1.5 }}>
                    <span style={{ fontWeight: 600 }}>{historyLine(e)}</span>
                    <span style={{ color: ui.muted }}>{e.by} · <time dateTime={e.at}>{formatDateTime(e.at)}</time></span>
                  </span>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>

      {props.proposalSlot}

      {confirming && (
        <div
          style={{ position: "fixed", inset: 0, zIndex: 10, background: "rgba(3, 6, 15, 0.72)", display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "160px 24px 24px", boxSizing: "border-box" }}
        >
          <section ref={dialogRef} role="alertdialog" aria-modal="true" aria-labelledby="bd-del-title" aria-describedby="bd-del-desc" style={{ width: "100%", maxWidth: 480, boxSizing: "border-box", padding: 28, borderRadius: 16, background: ui.surface, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 16 }}>
            <h3 id="bd-del-title" style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>{brand.name} kalıcı olarak silinsin mi?</h3>
            <p id="bd-del-desc" style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>
              Markanın bilgileri, notu ve aşama geçmişi kalıcı olarak silinir. Bu işlem geri alınamaz.
            </p>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
              <button ref={cancelRef} type="button" onClick={closeDialog} disabled={deleting} style={secondaryButton}>Vazgeç</button>
              <button ref={confirmRef} type="button" onClick={props.onDelete} aria-disabled={deleting} style={{ ...primaryButton, background: deleting ? "#7F1D1D" : "#B91C1C" }}>
                {deleting ? "Siliniyor…" : "Kalıcı olarak sil"}
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
