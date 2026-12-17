"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  BRAND_LIMITS,
  BRAND_PROFILE_FIELDS,
  BRAND_PROFILE_LABELS,
  BRAND_STAGES,
  BRAND_STAGE_LABELS,
  EMAIL_PATTERN,
  INSTAGRAM_PATTERN,
  WEBSITE_PATTERN,
  type Brand,
  type BrandInput,
  type BrandProfileField,
  type BrandStage,
} from "@bdm/shared";
import { busyButton, card, inputStyle, primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0012: add or edit a brand (design `BrandForm`, version 1796737021-4df5). Only the name is
   required; the start stage is chosen when adding only (R-3), editing never touches it (AC-5).
   Spec 0015 G-2: the e-mail is asked when adding only — it becomes the brand's primary contact; after
   that the addresses are managed in "İletişim kişileri" on the brand page.
   Spec 0019 R-1 (design `BrandForm`, version 1797369856-e53c): product/service, target audience and
   tone, 300 characters each, grouped as "İş birliği önerisi için" with a live counter. */

export type BrandFormValues = {
  name: string;
  instagram: string;
  email: string;
  website: string;
  category: string;
  note: string;
  product: string;
  audience: string;
  tone: string;
  stage: BrandStage;
};

type Field = "name" | "instagram" | "email" | "website" | "category" | "note" | BrandProfileField;
export type BrandFieldErrors = Partial<Record<Field, string>>;
const FIELD_ORDER: Field[] = ["name", "instagram", "category", "email", "website", "note", ...BRAND_PROFILE_FIELDS];
const PROFILE_MAX: Record<BrandProfileField, number> = {
  product: BRAND_LIMITS.productMax,
  audience: BRAND_LIMITS.audienceMax,
  tone: BRAND_LIMITS.toneMax,
};

/** A rejection from the server: field messages, the clashing brand (AC-4) or a general message. */
export type BrandFormFailure = {
  fields?: BrandFieldErrors;
  taken?: { field: "name" | "instagram"; message: string; brandId: string; brandName: string };
  message?: string;
};

export const EMPTY_VALUES: BrandFormValues = {
  name: "",
  instagram: "",
  email: "",
  website: "",
  category: "",
  note: "",
  product: "",
  audience: "",
  tone: "",
  stage: "candidate",
};

export function valuesOf(b: Brand): BrandFormValues {
  return {
    name: b.name,
    instagram: b.instagram,
    email: "",
    website: b.website,
    category: b.category,
    note: b.note,
    product: b.product,
    audience: b.audience,
    tone: b.tone,
    stage: b.stage,
  };
}

/** The same rules and messages as services/api/app/brand_rules.py (AC-3). */
export function checkBrandForm(v: BrandFormValues, mode: "add" | "edit" = "add"): BrandFieldErrors {
  const e: BrandFieldErrors = {};
  const name = v.name.trim();
  if (name.length < BRAND_LIMITS.nameMin || name.length > BRAND_LIMITS.nameMax) {
    e.name = name.length === 0 ? "Marka adını yazın (1–80 karakter)." : `Marka adı 1 ile 80 karakter arasında olmalı (şu an ${name.length}).`;
  }
  const ig = v.instagram.trim();
  if (ig && !INSTAGRAM_PATTERN.test(ig)) {
    e.instagram = "Instagram kullanıcı adı yalnızca harf, rakam, nokta ve alt çizgi içerebilir (en fazla 30 karakter).";
  }
  const email = mode === "add" ? v.email.trim() : "";
  if (email && (email.length > BRAND_LIMITS.emailMax || !EMAIL_PATTERN.test(email))) {
    e.email = "Geçerli bir e-posta adresi girin (örn. ad@alanadi.com).";
  }
  const web = v.website.trim();
  if (web && (web.length > BRAND_LIMITS.websiteMax || !WEBSITE_PATTERN.test(web))) {
    e.website = "Web sitesi http:// ya da https:// ile başlayan bir adres olmalı.";
  }
  const cat = v.category.trim();
  if (cat.length > BRAND_LIMITS.categoryMax) e.category = `Kategori en fazla 40 karakter olmalı (şu an ${cat.length}).`;
  const note = v.note.trim();
  if (note.length > BRAND_LIMITS.noteMax) e.note = `Not en fazla 2000 karakter olmalı (şu an ${note.length}).`;
  for (const f of BRAND_PROFILE_FIELDS) {
    const n = v[f].trim().length;
    if (n > PROFILE_MAX[f]) e[f] = `${BRAND_PROFILE_LABELS[f]} en fazla ${PROFILE_MAX[f]} karakter olmalı (şu an ${n}).`;
  }
  return e;
}

/** What the server receives: trimmed text; on add, empty optionals are left out. */
export function toInput(v: BrandFormValues, mode: "add" | "edit"): BrandInput {
  const out: Record<string, string> = { name: v.name.trim() };
  for (const f of ["instagram", "email", "website", "category", "note", ...BRAND_PROFILE_FIELDS] as const) {
    if (f === "email" && mode === "edit") continue; // G-2: no e-mail field when editing
    const value = v[f].trim();
    if (mode === "edit" || value) out[f] = value;
  }
  if (mode === "add") out.stage = v.stage;
  return out as BrandInput;
}

const HELP: Record<Field, string> = {
  name: "1–80 karakter. Bu şirkette aynı adla ikinci bir marka olamaz.",
  instagram: "İsteğe bağlı. Harf, rakam, nokta ve alt çizgi; en fazla 30 karakter.",
  category: "En fazla 40 karakter, örn. Kozmetik.",
  email: "İsteğe bağlı. Doluysa markanın birincil iletişim kişisi olur; diğer kişileri markanın sayfasından eklersiniz.",
  website: "İsteğe bağlı. http:// ya da https:// ile başlayan adres.",
  note: "En fazla 2000 karakter. İş için gerekmeyen kişisel bilgi yazmayın.",
  product: "",
  audience: "",
  tone: "",
};
const LABELS: Record<Field, string> = {
  name: "Marka adı",
  instagram: "Instagram kullanıcı adı",
  category: "Kategori",
  email: "E-posta",
  website: "Web sitesi",
  note: "Not",
  ...BRAND_PROFILE_LABELS,
};
const PROFILE_ROWS: Record<BrandProfileField, number> = { product: 2, audience: 3, tone: 2 };
const PROFILE_PLACEHOLDER: Partial<Record<BrandProfileField, string>> = { tone: "Örn. samimi, sade; hayvan deneyi yok" };

const fieldId = (f: Field) => `bf-${f}`;

interface BrandFormProps {
  mode: "add" | "edit";
  initial?: BrandFormValues;
  /** shown in the back link while editing */
  brandName?: string;
  submitting: boolean;
  failure: BrandFormFailure | null;
  onSubmit: (input: BrandInput) => void;
  onCancel: () => void;
  onOpenBrand: (id: string) => void;
  /** spec 0020 R-10: a note above the fields when the form opens filled in from brand discovery */
  notice?: string;
}

export function BrandForm({ mode, initial, brandName, submitting, failure, onSubmit, onCancel, onOpenBrand, notice }: BrandFormProps) {
  const [values, setValues] = useState<BrandFormValues>(initial ?? EMPTY_VALUES);
  const [local, setLocal] = useState<BrandFieldErrors>({});
  const formRef = useRef<HTMLFormElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);

  // verify round 1 G-3: opening the form moves the focus to its title (it was left on the page body)
  useEffect(() => titleRef.current?.focus(), []);

  const serverFields: BrandFieldErrors = { ...(failure?.fields ?? {}) };
  if (failure?.taken) {
    serverFields[failure.taken.field] =
      failure.taken.field === "instagram"
        ? // handles are ASCII and stored with Python's lower(): "I" → "i", never the Turkish "ı" (M-1)
          `@${values.instagram.trim().replace(/^@/, "").toLowerCase()} bu şirkette zaten kayıtlı (büyük/küçük harf farkı yok sayılır).`
        : "Bu adla bir marka bu şirkette zaten kayıtlı (büyük/küçük harf farkı yok sayılır).";
  }
  const shown: BrandFieldErrors = { ...local, ...serverFields };
  const count = FIELD_ORDER.filter((f) => shown[f]).length;
  const prefix = mode === "add" ? "Marka eklenmedi" : "Marka kaydedilmedi";
  let summary = "";
  if (failure?.taken) {
    const m = failure.taken.message;
    summary = `${prefix}: ${m.charAt(0).toLocaleLowerCase("tr")}${m.slice(1)}`;
  } else if (count > 0) {
    summary = `${prefix}: ${count} alanı düzeltin.`;
  } else if (failure?.message) {
    summary = `${prefix}: ${failure.message}`;
  }

  const focusFirst = (errs: BrandFieldErrors) => {
    const first = FIELD_ORDER.find((f) => errs[f]);
    if (first) (formRef.current?.querySelector(`#${fieldId(first)}`) as HTMLElement | null)?.focus();
  };

  // a new server answer moves the focus to its first bad field
  useEffect(() => {
    if (failure?.fields || failure?.taken) focusFirst({ ...failure.fields, ...(failure.taken ? { [failure.taken.field]: "x" } : {}) });
  }, [failure]); // only a new answer: focusFirst is rebuilt every render

  const set = (f: keyof BrandFormValues) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setValues((v) => ({ ...v, [f]: e.target.value }));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    const errs = checkBrandForm(values, mode);
    setLocal(errs);
    if (Object.keys(errs).length > 0) {
      focusFirst(errs);
      return;
    }
    onSubmit(toInput(values, mode));
  };

  const input = (f: Field, type = "text") => {
    const bad = Boolean(shown[f]);
    const helpId = `${fieldId(f)}-help`;
    const common = {
      id: fieldId(f),
      value: values[f],
      onChange: set(f),
      disabled: submitting,
      "aria-invalid": bad || undefined,
      "aria-describedby": helpId,
    };
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <label htmlFor={fieldId(f)} style={{ fontSize: 14, fontWeight: 600 }}>
          {LABELS[f]}
          {f === "name" && <span style={{ fontWeight: 400, color: ui.muted }}> (zorunlu)</span>}
        </label>
        {f === "note" ? (
          <textarea {...common} rows={4} style={{ ...inputStyle(bad), height: "auto", minHeight: 110, padding: "12px 14px", lineHeight: 1.5, resize: "vertical" }} />
        ) : (
          <input {...common} type={type} aria-required={f === "name" || undefined} style={inputStyle(bad)} />
        )}
        <p id={helpId} style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: bad ? ui.errorFg : ui.muted }}>
          {shown[f] ?? HELP[f]}
        </p>
      </div>
    );
  };

  // spec 0019: an optional proposal field with its live counter; the error, when any, is bound to it
  const profileInput = (f: BrandProfileField) => {
    const bad = Boolean(shown[f]);
    const errId = `${fieldId(f)}-err`;
    const countId = `${fieldId(f)}-count`;
    const n = values[f].trim().length;
    return (
      <div key={f} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <label htmlFor={fieldId(f)} style={{ fontSize: 14, fontWeight: 600 }}>
          {LABELS[f]}
          <span style={{ fontWeight: 400, color: ui.muted }}> (isteğe bağlı)</span>
        </label>
        <textarea
          id={fieldId(f)}
          value={values[f]}
          onChange={set(f)}
          disabled={submitting}
          rows={PROFILE_ROWS[f]}
          placeholder={PROFILE_PLACEHOLDER[f]}
          aria-invalid={bad || undefined}
          aria-describedby={bad ? `${errId} ${countId}` : countId}
          style={{ ...inputStyle(bad), height: "auto", padding: "12px 14px", lineHeight: 1.5, resize: "vertical" }}
        />
        <div style={{ display: "flex", justifyContent: bad ? "space-between" : "flex-end", gap: 12, fontSize: 13, lineHeight: 1.5 }}>
          {bad && (
            <span id={errId} style={{ color: ui.errorFg }}>
              {shown[f]}
            </span>
          )}
          <span id={countId} style={{ color: n > PROFILE_MAX[f] ? ui.errorFg : ui.muted, flexShrink: 0 }}>
            {n} / {PROFILE_MAX[f]}
          </span>
        </div>
      </div>
    );
  };

  return (
    <section data-testid="brand-form" aria-labelledby="bf-title" style={{ display: "flex", flexDirection: "column", gap: 24, maxWidth: 760, margin: "0 auto", width: "100%", textAlign: "left" }}>
      <button type="button" onClick={onCancel} style={{ ...secondaryButton, border: 0, alignSelf: "flex-start", paddingLeft: 0, color: "#C7D2FE" }}>
        ‹ {mode === "edit" ? brandName : "Markalara dön"}
      </button>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h2 ref={titleRef} id="bf-title" tabIndex={-1} style={{ margin: 0, fontSize: 28, fontWeight: 700, outline: "none" }}>{mode === "edit" ? "Markayı düzenle" : "Marka ekle"}</h2>
        <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>Yalnızca marka adı zorunlu. Diğer bilgileri sonra da ekleyebilirsiniz.</p>
      </div>
      {notice && (
        <p role="note" data-testid="brand-form-notice" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: "#0F1D3A", border: "1px solid #1E40AF", color: "#BFDBFE", fontSize: 14, lineHeight: 1.5 }}>
          {notice}
        </p>
      )}

      <div role="alert" data-testid="brand-form-summary">
        {summary && (
          <div style={{ padding: "14px 16px", borderRadius: 12, background: ui.errorBg, border: `1px solid ${ui.errorBd}`, color: ui.errorFg, fontSize: 15, lineHeight: 1.5, display: "flex", flexDirection: "column", gap: 6 }}>
            <span>{summary}</span>
            {failure?.taken && (
              <button type="button" onClick={() => onOpenBrand(failure.taken!.brandId)} style={{ ...secondaryButton, border: 0, padding: 0, alignSelf: "flex-start", color: "#FECACA", textDecoration: "underline" }}>
                Var olan markayı aç: {failure.taken.brandName}
              </button>
            )}
          </div>
        )}
      </div>

      <form ref={formRef} onSubmit={submit} noValidate aria-busy={submitting} style={{ ...card, display: "flex", flexDirection: "column", gap: 22 }}>
        {input("name")}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 260px), 1fr))", gap: "22px 16px" }}>
          {input("instagram")}
          {input("category")}
          {mode === "add" && input("email", "email")}
          {input("website", "url")}
        </div>
        {mode === "add" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 320 }}>
            <label htmlFor="bf-stage" style={{ fontSize: 14, fontWeight: 600 }}>Başlangıç aşaması</label>
            <select id="bf-stage" value={values.stage} onChange={set("stage")} disabled={submitting} aria-describedby="bf-stage-help" style={inputStyle(false)}>
              {BRAND_STAGES.map((s) => (
                <option key={s} value={s}>{BRAND_STAGE_LABELS[s]}</option>
              ))}
            </select>
            <p id="bf-stage-help" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>Sonraki değişiklikler markanın sayfasından yapılır ve geçmişe yazılır.</p>
          </div>
        )}
        {input("note")}
        <fieldset style={{ margin: 0, padding: 0, border: 0, display: "flex", flexDirection: "column", gap: 18 }}>
          <legend style={{ padding: 0, marginBottom: 6, fontSize: 16, fontWeight: 700 }}>İş birliği önerisi için</legend>
          <p style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
            Bu üç alan yalnızca öneriye gider; öneriye dayalı taslaklar öneriyi kullanır. Not alanı gitmez.
          </p>
          {BRAND_PROFILE_FIELDS.map(profileInput)}
        </fieldset>
        <div style={{ padding: "12px 14px", borderRadius: 10, background: ui.infoBg, border: `1px solid ${ui.infoBd}`, color: ui.infoFg, fontSize: 14, lineHeight: 1.5 }}>
          E-posta ve not kişisel veri içerebilir. Yalnızca bu şirkette rolü olan üyeler görür; marka silinince kalıcı olarak silinir.
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
          <button type="button" onClick={onCancel} disabled={submitting} style={secondaryButton}>Vazgeç</button>
          <button type="submit" aria-disabled={submitting} style={submitting ? busyButton : primaryButton}>
            {submitting ? "Kaydediliyor…" : mode === "edit" ? "Değişiklikleri kaydet" : "Markayı ekle"}
          </button>
        </div>
      </form>
    </section>
  );
}
