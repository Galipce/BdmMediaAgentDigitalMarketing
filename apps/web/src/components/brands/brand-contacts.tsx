"use client";

import React, { useEffect, useRef, useState } from "react";
import { CONTACT_LIMITS, EMAIL_PATTERN, type Contact } from "@bdm/shared";
import { contactsApi, type ContactsApi } from "../../lib/contacts-client";
import type { ApiFailure } from "../../lib/workspaces-client";
import { busyButton, card, dangerButton, inputStyle, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0015: a brand's contacts (design `BrandContactsView`, version 1796910726-c3c1). Editors and
   managers add, edit, delete and make one primary (C-5); a viewer only reads (CB-1). The primary one is
   listed first, the others in the order added (G-8). Every change answers with the whole list. A name
   is shown in the panel only; an e-mail carries the address alone (G-5). */

type Field = "email" | "name";
type FieldErrors = Partial<Record<Field, string>>;
type Form = { kind: "add" } | { kind: "edit"; id: string; label: string };

interface BrandContactsProps {
  workspaceId: string;
  brandId: string;
  contacts: Contact[];
  canWrite: boolean;
  api?: ContactsApi;
  onChange: (contacts: Contact[]) => void;
  /** the brand is gone or no longer visible: the page shows "Marka bulunamadı" */
  onGone: () => void;
}

const EMAIL_MESSAGE = "Geçerli bir e-posta adresi girin (örn. ad@alanadi.com).";

/** The same rules and messages as services/api/app/contact_rules.py (CB-2). */
export function checkContact(email: string, name: string): FieldErrors {
  const e: FieldErrors = {};
  const address = email.trim();
  if (!address || address.length > CONTACT_LIMITS.emailMax || !EMAIL_PATTERN.test(address)) e.email = EMAIL_MESSAGE;
  const n = name.trim();
  if (n.length > CONTACT_LIMITS.nameMax) e.name = `Ad en fazla ${CONTACT_LIMITS.nameMax} karakter olabilir (şu an ${n.length}).`;
  return e;
}

export const contactLabel = (c: Pick<Contact, "name" | "email">) => c.name || c.email;

const smallButton: React.CSSProperties = { ...secondaryButton, minHeight: 44, padding: "0 12px", fontSize: 14 };

export function BrandContacts(props: BrandContactsProps) {
  const { workspaceId: ws, brandId, contacts, canWrite, api = contactsApi } = props;
  const [form, setForm] = useState<Form | null>(null);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [alert, setAlert] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState<Contact | null>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const addRef = useRef<HTMLButtonElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const openerRef = useRef<HTMLButtonElement | null>(null);

  const full = contacts.length >= CONTACT_LIMITS.perBrand;

  const open = (next: Form, values: { email: string; name: string } = { email: "", name: "" }) => {
    setForm(next);
    setEmail(values.email);
    setName(values.name);
    setErrors({});
    setAlert(null);
    setTimeout(() => emailRef.current?.focus(), 0);
  };
  const closeForm = () => {
    setForm(null);
    setErrors({});
    setAlert(null);
    setTimeout(() => (addRef.current ?? titleRef.current)?.focus(), 0);
  };

  /** A rejection: field messages, a taken address, the limit, a contact someone deleted. */
  const failed = (f: ApiFailure, action: string) => {
    if (f.status === 404 && (f.code === "BRAND_NOT_FOUND" || f.code === "WORKSPACE_NOT_FOUND")) {
      props.onGone();
      return;
    }
    const fields: FieldErrors = {};
    for (const d of f.details) {
      if (d.field === "email" || d.field === "name") fields[d.field] = d.message;
    }
    if (f.code === "CONTACT_EMAIL_TAKEN") fields.email = "Bu adres bu markanın kişilerinde zaten kayıtlı (büyük/küçük harf ve boşluk farkı sayılmaz).";
    setErrors(fields);
    const count = Object.keys(fields).length;
    setAlert(f.code === "VALIDATION_FAILED" && count > 0 ? `${action}: ${count} alanı düzeltin.` : `${action}: ${f.message}`);
    if (fields.email) emailRef.current?.focus();
    else if (fields.name) nameRef.current?.focus();
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form || busy) return;
    const action = form.kind === "add" ? "Kaydedilmedi" : "Değişiklik kaydedilmedi";
    const local = checkContact(email, name);
    setErrors(local);
    if (Object.keys(local).length > 0) {
      setAlert(`${action}: ${Object.keys(local).length} alanı düzeltin.`);
      (local.email ? emailRef : nameRef).current?.focus();
      return;
    }
    setBusy(true);
    const input = { email: email.trim(), name: name.trim() };
    const res = form.kind === "add" ? await api.add(ws, brandId, input) : await api.edit(ws, brandId, form.id, input);
    setBusy(false);
    if (res.ok) {
      props.onChange(res.data.contacts);
      closeForm();
    } else {
      failed(res, action);
    }
  };

  const change = async (run: () => ReturnType<ContactsApi["remove"]>, action: string) => {
    if (busy) return;
    setBusy(true);
    setAlert(null);
    const res = await run();
    setBusy(false);
    if (res.ok) props.onChange(res.data.contacts);
    else failed(res, action);
    return res.ok;
  };

  const closeDialog = () => {
    setConfirming(null);
    setTimeout(() => (openerRef.current?.isConnected ? openerRef.current : titleRef.current)?.focus(), 0);
  };

  // the delete confirmation keeps the focus (Tab cycles its two buttons) and Esc closes it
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

  const next = confirming?.primary ? contacts.find((c) => c.id !== confirming.id) : undefined;

  return (
    <section data-testid="brand-contacts" aria-labelledby="ct-title" style={{ ...card, display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
          <h3 ref={titleRef} id="ct-title" tabIndex={-1} style={{ margin: 0, fontSize: 17, fontWeight: 700, outline: "none" }}>İletişim kişileri</h3>
          <span data-testid="contacts-count" style={{ fontSize: 13, color: ui.muted }}>{contacts.length} / {CONTACT_LIMITS.perBrand}</span>
        </div>
        {canWrite && contacts.length > 0 && !full && !form && (
          <button ref={addRef} type="button" onClick={() => open({ kind: "add" })} style={smallButton}>+ Kişi ekle</button>
        )}
      </div>

      {contacts.length === 0 && (
        <div style={{ padding: "28px 20px", borderRadius: 12, border: `1px dashed ${ui.inputBorder}`, background: ui.panel, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 10 }}>
          <p style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Henüz iletişim kişisi yok.</p>
          <p style={{ margin: 0, maxWidth: 440, fontSize: 14, lineHeight: 1.55, color: ui.muted }}>
            {canWrite
              ? "Taslakları Gmail ile göndermek için markaya en az bir kişi ekleyin. Her kişinin e-postası zorunlu, adı isteğe bağlıdır."
              : "Kişileri bu şirketin Editörü ya da Yöneticisi ekler."}
          </p>
          {canWrite && !form && <button type="button" onClick={() => open({ kind: "add" })} style={primaryButton}>İlk kişiyi ekle</button>}
        </div>
      )}

      {contacts.length > 0 && (
        <ul data-testid="contact-list" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {contacts.map((c) => {
            const who = contactLabel(c);
            const editing = form?.kind === "edit" && form.id === c.id;
            return (
              <li key={c.id} style={{ padding: "12px 14px", borderRadius: 12, background: editing ? "#1E1B4B" : ui.bg, border: `1px solid ${editing ? "#6366F1" : ui.border}`, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "10px 16px" }}>
                <span style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0, flex: "1 1 240px" }}>
                  <span style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                    <span style={{ fontSize: 15, fontWeight: 600, overflowWrap: "anywhere" }}>{who}</span>
                    {c.primary && (
                      <span data-testid="primary-badge" style={{ padding: "1px 8px", borderRadius: 999, background: "#1E1B4B", border: "1px solid #6366F1", color: "#C7D2FE", fontSize: 12, fontWeight: 700 }}>Birincil</span>
                    )}
                  </span>
                  {c.name ? (
                    <a href={`mailto:${c.email}`} style={{ fontSize: 14, color: "#C7D2FE", textUnderlineOffset: 3, overflowWrap: "anywhere" }}>{c.email}</a>
                  ) : (
                    <span style={{ fontSize: 14, color: ui.muted }}>Ad girilmemiş</span>
                  )}
                </span>
                {canWrite && (
                  <span style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {!c.primary && (
                      <button type="button" aria-label={`Birincil yap: ${who}`} aria-disabled={busy} onClick={() => void change(() => api.makePrimary(ws, brandId, c.id), "Birincil değişmedi")} style={smallButton}>Birincil yap</button>
                    )}
                    <button type="button" aria-label={`Düzenle: ${who}`} onClick={() => open({ kind: "edit", id: c.id, label: who }, { email: c.email, name: c.name })} style={smallButton}>Düzenle</button>
                    <button
                      type="button"
                      aria-label={`Sil: ${who}`}
                      onClick={(e) => {
                        openerRef.current = e.currentTarget;
                        setConfirming(c);
                      }}
                      style={{ ...smallButton, borderColor: ui.errorBd, color: ui.errorFg }}
                    >
                      Sil
                    </button>
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {canWrite && full && (
        <p role="status" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.55 }}>
          Bir markada en fazla {CONTACT_LIMITS.perBrand} iletişim kişisi olabilir. Yeni kişi eklemek için önce birini silin.
        </p>
      )}

      <div role="alert" data-testid="contacts-alert">
        {alert && !form && (
          <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>{alert}</div>
        )}
      </div>

      {canWrite && form && (
        <form aria-labelledby="cf-title" aria-busy={busy} noValidate onSubmit={(e) => void submit(e)} style={{ padding: "18px 20px", borderRadius: 12, background: ui.bg, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 14 }}>
          <h4 id="cf-title" style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>{form.kind === "add" ? "Kişi ekle" : `Kişiyi düzenle: ${form.label}`}</h4>
          <div role="alert" data-testid="contact-form-alert">
            {alert && (
              <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 14, lineHeight: 1.5 }}>{alert}</div>
            )}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 260px), 1fr))", gap: 14 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <label htmlFor="cf-email" style={{ fontSize: 14, fontWeight: 600 }}>E-posta <span style={{ color: ui.muted, fontWeight: 500 }}>(zorunlu)</span></label>
              <input ref={emailRef} id="cf-email" type="email" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} disabled={busy} aria-required="true" aria-invalid={Boolean(errors.email) || undefined} aria-describedby="cf-email-msg" style={inputStyle(Boolean(errors.email))} />
              <span id="cf-email-msg" style={{ fontSize: 13, lineHeight: 1.45, color: errors.email ? ui.errorFg : ui.muted }}>{errors.email ?? `En fazla ${CONTACT_LIMITS.emailMax} karakter.`}</span>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <label htmlFor="cf-name" style={{ fontSize: 14, fontWeight: 600 }}>Ad / etiket <span style={{ color: ui.muted, fontWeight: 500 }}>(isteğe bağlı)</span></label>
              <input ref={nameRef} id="cf-name" type="text" autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} disabled={busy} aria-invalid={Boolean(errors.name) || undefined} aria-describedby="cf-name-msg" style={inputStyle(Boolean(errors.name))} />
              <span id="cf-name-msg" style={{ fontSize: 13, lineHeight: 1.45, color: errors.name ? ui.errorFg : ui.muted }}>{errors.name ?? `En fazla ${CONTACT_LIMITS.nameMax} karakter · ör. Ayşe — PR`}</span>
            </div>
          </div>
          <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>Ad yalnızca panelde görünür; e-postanın Kime ve Bilgi (CC) satırlarına yalnızca adres yazılır.</p>
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
            <button type="button" onClick={closeForm} disabled={busy} style={secondaryButton}>Vazgeç</button>
            <button type="submit" aria-disabled={busy} style={busy ? busyButton : primaryButton}>
              {busy ? "Kaydediliyor…" : form.kind === "add" ? "Kişiyi kaydet" : "Değişiklikleri kaydet"}
            </button>
          </div>
        </form>
      )}

      {confirming && (
        <div style={{ position: "fixed", inset: 0, zIndex: 10, background: "rgba(3, 6, 15, 0.72)", display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "160px 16px 16px", boxSizing: "border-box" }}>
          <section ref={dialogRef} role="alertdialog" aria-modal="true" aria-labelledby="cd-title" aria-describedby="cd-desc" style={{ width: "100%", maxWidth: 480, boxSizing: "border-box", padding: 28, borderRadius: 16, background: ui.surface, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 16 }}>
            <h3 id="cd-title" style={{ margin: 0, fontSize: 20, fontWeight: 700, overflowWrap: "anywhere" }}>{contactLabel(confirming)} silinsin mi?</h3>
            <div id="cd-desc" style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>
              {confirming.primary && (
                <p style={{ margin: 0 }}>
                  {next ? `Bu kişi birincil. Silinince listedeki bir sonraki kişi, ${contactLabel(next)}, birincil olur.` : "Bu, markanın tek kişisi. Silinince marka için Gmail ile gönderim yapılamaz."}
                </p>
              )}
              <p style={{ margin: 0 }}>Daha önce gönderilen e-postaların alıcı kayıtları değişmez.</p>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
              <button ref={cancelRef} type="button" onClick={closeDialog} disabled={busy} style={secondaryButton}>Vazgeç</button>
              <button
                ref={confirmRef}
                type="button"
                aria-disabled={busy}
                onClick={async () => {
                  const c = confirming;
                  const ok = await change(() => api.remove(ws, brandId, c.id), "Kişi silinmedi");
                  if (ok !== undefined) {
                    setConfirming(null);
                    setTimeout(() => titleRef.current?.focus(), 0);
                  }
                }}
                style={{ ...dangerButton, background: busy ? "#7F1D1D" : "#B91C1C", color: "#FFFFFF", border: 0 }}
              >
                {busy ? "Siliniyor…" : "Kişiyi sil"}
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
