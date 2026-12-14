"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  formatBytes,
  formatDuration,
  mediaEditProblems,
  tagsFromText,
  type MediaItem,
  type MediaLinkResponse,
} from "@bdm/shared";
import { typeLabel, type MediaApi } from "../../lib/media-client";
import { formatDateTime } from "../../lib/brands-client";
import { fieldErrors } from "../../lib/workspaces-client";
import { Alert, dangerButton, inputStyle, primaryButton, secondaryButton, ui } from "../ui";


/* Spec 0017 — a file's page: the image preview or the browser's own video player, the facts, name and
   tags (Editör/Yönetici), İndir (everyone), Sil with a confirmation (Yönetici). Links are five-minute
   ones made for this member; they are made again before they run out (R-6). */

const LINK_REFRESH_MS = 4 * 60 * 1000;

interface MediaDetailProps {
  workspaceId: string;
  item: MediaItem | null;
  canWrite: boolean;
  canDelete: boolean;
  api: MediaApi;
  onBack: () => void;
  onChanged: (item: MediaItem) => void;
  onDeleted: (name: string) => void;
}

export function MediaDetail({ workspaceId, item, canWrite, canDelete, api, onBack, onChanged, onDeleted }: MediaDetailProps) {
  const [links, setLinks] = useState<MediaLinkResponse | null>(null);
  const [gone, setGone] = useState(item === null);
  const [linkError, setLinkError] = useState<string | null>(null);
  const [name, setName] = useState(item?.name ?? "");
  const [tags, setTags] = useState(item?.tags.join(", ") ?? "");
  const [errors, setErrors] = useState<{ name?: string; tags?: string }>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const deleteRef = useRef<HTMLButtonElement>(null);
  // VERIFY r1 UI-2: opening a file moves the keyboard to its name (or, when it is gone, to the way back)
  // review r5 F-2: also when the file drops out of the list while open (item becomes null, gone stays false)
  const landing = useRef<HTMLElement>(null);
  const away = gone || !item;
  useEffect(() => landing.current?.focus(), [away]);
  const closeDialog = useCallback(() => {
    setConfirming(false);
    setTimeout(() => deleteRef.current?.focus(), 0);
  }, []);
  const itemId = item?.id ?? null;

  const loadLinks = useCallback(async () => {
    if (!itemId) return;
    const res = await api.links(workspaceId, itemId);
    if (res.ok) {
      setLinks(res.data);
      setLinkError(null);
    } else if (res.code === "MEDIA_NOT_FOUND") setGone(true);
    else setLinkError(res.message);
  }, [api, workspaceId, itemId]);

  useEffect(() => {
    void loadLinks();
    const timer = setInterval(() => void loadLinks(), LINK_REFRESH_MS);
    return () => clearInterval(timer);
  }, [loadLinks]);

  const back = (
    <a
      ref={away ? (landing as React.RefObject<HTMLAnchorElement>) : undefined}
      href="#medya"
      onClick={(e) => {
        e.preventDefault();
        onBack();
      }}
      style={{ fontSize: 14, fontWeight: 600, color: ui.link }}
    >
      ‹ Medyaya dön
    </a>
  );

  if (away) {
    return (
      <section aria-label="Dosya" style={{ display: "flex", flexDirection: "column", gap: 16, textAlign: "left" }}>
        {back}
        <Alert tone="error" title="Dosya bulunamadı.">Silinmiş olabilir.</Alert>
      </section>
    );
  }

  const facts = [
    typeLabel(item),
    formatBytes(item.sizeBytes),
    ...(item.kind === "image" && item.width && item.height ? [`${item.width}×${item.height}`] : []),
    ...(item.kind === "video" && item.durationSeconds !== null ? [formatDuration(item.durationSeconds)] : []),
    `yükleyen ${item.uploadedBy}`,
    formatDateTime(item.uploadedAt),
    ...(!canWrite && item.tags.length ? [`etiketler: ${item.tags.join(", ")}`] : []),
  ].join(" · ");

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(null);
    setFailure(null);
    const tagList = tagsFromText(tags);
    const problems = mediaEditProblems(name, tagList);
    setErrors(problems);
    if (problems.name || problems.tags) return;
    setSaving(true);
    const res = await api.edit(workspaceId, item.id, { name: name.trim(), tags: tagList });
    setSaving(false);
    if (res.ok) {
      onChanged(res.data.item);
      setName(res.data.item.name);
      setTags(res.data.item.tags.join(", "));
      setSaved("Kaydedildi.");
    } else if (res.code === "MEDIA_NOT_FOUND") setGone(true);
    else if (res.code === "VALIDATION_FAILED") setErrors(fieldErrors(res) as { name?: string; tags?: string });
    else setFailure(res.message);
  };

  const remove = async () => {
    setDeleting(true);
    const res = await api.remove(workspaceId, item.id);
    setDeleting(false);
    if (res.ok || res.code === "MEDIA_NOT_FOUND") {
      setConfirming(false);
      onDeleted(item.name);
    } else {
      closeDialog();
      setFailure(res.message);
    }
  };

  return (
    <section aria-labelledby="media-detail-title" style={{ display: "flex", flexDirection: "column", gap: 16, textAlign: "left" }}>
      {back}
      {item.kind === "image" ? (
        links ? (
          <img
            src={links.viewUrl}
            alt={item.name}
            style={{ width: "100%", maxHeight: 420, objectFit: "contain", borderRadius: 14, background: "#1E293B" }}
          />
        ) : (
          <div aria-hidden="true" style={{ width: "100%", height: 300, borderRadius: 14, background: "#1E293B" }} />
        )
      ) : links ? (
        <video
          controls
          preload="metadata"
          src={links.viewUrl}
          aria-label={`Video oynatıcı: ${item.name}`}
          style={{ width: "100%", maxHeight: 420, borderRadius: 14, background: "#000000" }}
        />
      ) : (
        <div aria-hidden="true" style={{ width: "100%", height: 320, borderRadius: 14, background: "#000000" }} />
      )}
      <h2 id="media-detail-title" ref={landing as React.RefObject<HTMLHeadingElement>} tabIndex={-1} style={{ margin: 0, fontSize: 20, fontWeight: 700, overflowWrap: "anywhere", outline: "none" }}>
        {item.name}
      </h2>
      <p data-testid="media-facts" style={{ margin: 0, fontSize: 14, color: ui.muted }}>{facts}</p>
      {linkError && (
        <Alert
          tone="error"
          title="Dosya açılamadı."
          action={
            <button type="button" style={secondaryButton} onClick={() => void loadLinks()}>
              Tekrar dene
            </button>
          }
        >
          {linkError}
        </Alert>
      )}
      {failure && <Alert tone="error" title={failure} />}
      {saved && (
        <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 600, color: "#6EE7B7" }}>{saved}</p>
      )}

      {canWrite ? (
        <form
          noValidate
          onSubmit={save}
          style={{ padding: 20, borderRadius: 14, background: ui.surface, border: `1px solid ${ui.border}`, display: "flex", flexDirection: "column", gap: 14 }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <label htmlFor="md-name" style={{ fontSize: 14, fontWeight: 600 }}>Dosya adı</label>
            <input
              id="md-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              aria-invalid={errors.name ? true : undefined}
              aria-describedby={errors.name ? "md-name-err" : "md-name-hint"}
              style={inputStyle(Boolean(errors.name))}
            />
            {errors.name ? (
              <span id="md-name-err" role="alert" style={{ fontSize: 13, color: ui.errorFg }}>{errors.name}</span>
            ) : (
              <span id="md-name-hint" style={{ fontSize: 13, color: ui.muted }}>En fazla 120 karakter.</span>
            )}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <label htmlFor="md-tags" style={{ fontSize: 14, fontWeight: 600 }}>Etiketler</label>
            <input
              id="md-tags"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              aria-invalid={errors.tags ? true : undefined}
              aria-describedby={errors.tags ? "md-tags-err" : "md-tags-hint"}
              style={inputStyle(Boolean(errors.tags))}
            />
            {errors.tags ? (
              <span id="md-tags-err" role="alert" style={{ fontSize: 13, color: ui.errorFg }}>{errors.tags}</span>
            ) : (
              <span id="md-tags-hint" style={{ fontSize: 13, color: ui.muted }}>Virgülle ayırın; en fazla 5 etiket.</span>
            )}
          </div>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <button type="submit" disabled={saving} style={primaryButton}>
              {saving ? "Kaydediliyor…" : "Kaydet"}
            </button>
            <DownloadLink links={links} />
          </div>
        </form>
      ) : (
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <DownloadLink links={links} />
        </div>
      )}

      {canDelete && (
        <section
          aria-label="Tehlikeli işlem"
          style={{ padding: "16px 20px", borderRadius: 14, border: `1px solid ${ui.errorBd}`, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}
        >
          <p style={{ margin: 0, fontSize: 14, color: "#D1D5DB" }}>Dosya ve kaydı kalıcı olarak silinir. Yalnızca Yönetici.</p>
          <button ref={deleteRef} type="button" style={{ ...dangerButton, minHeight: 44 }} onClick={() => setConfirming(true)}>
            Sil
          </button>
        </section>
      )}
      {confirming && (
        <DeleteDialog name={item.name} busy={deleting} onCancel={closeDialog} onConfirm={() => void remove()} />
      )}
    </section>
  );
}

function DownloadLink({ links }: { links: MediaLinkResponse | null }) {
  const style: React.CSSProperties = {
    display: "inline-flex",
    alignItems: "center",
    minHeight: 46,
    padding: "0 18px",
    borderRadius: 10,
    border: "1px solid #4B5563",
    color: "#E5E7EB",
    fontSize: 15,
    fontWeight: 600,
    textDecoration: "none",
  };
  if (!links) return <span style={{ ...style, color: ui.muted }}>İndir</span>;
  return (
    <a href={links.downloadUrl} rel="noopener noreferrer" style={style}>
      İndir
    </a>
  );
}

function DeleteDialog({ name, busy, onCancel, onConfirm }: { name: string; busy: boolean; onCancel: () => void; onConfirm: () => void }) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  // the brand-detail rule (0012 verify G-2): Tab cycles between the two buttons, Esc closes anywhere
  useEffect(() => {
    cancelRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onCancel();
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
  }, [onCancel]);
  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 10, background: "rgba(3, 6, 15, 0.72)", display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "160px 24px 24px", boxSizing: "border-box" }}>
      <section
        ref={dialogRef}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="mdx-title"
        aria-describedby="mdx-desc"
        style={{ width: "100%", maxWidth: 480, boxSizing: "border-box", padding: 28, borderRadius: 16, background: ui.surface, border: `1px solid ${ui.inputBorder}`, display: "flex", flexDirection: "column", gap: 16 }}
      >
        <h3 id="mdx-title" style={{ margin: 0, fontSize: 20, fontWeight: 700, overflowWrap: "anywhere" }}>{name} silinsin mi?</h3>
        <p id="mdx-desc" style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#D1D5DB" }}>
          Dosya ve kaydı kalıcı olarak silinir; çöp kutusu yoktur. Bu işlem geri alınamaz.
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 12 }}>
          <button ref={cancelRef} type="button" style={secondaryButton} onClick={onCancel} disabled={busy}>
            Vazgeç
          </button>
          <button
            ref={confirmRef}
            type="button"
            aria-disabled={busy}
            style={{ ...primaryButton, background: busy ? "#7F1D1D" : "#B91C1C" }}
            onClick={() => {
              if (!busy) onConfirm();
            }}
          >
            {busy ? "Siliniyor…" : "Dosyayı sil"}
          </button>
        </div>
      </section>
    </div>
  );
}
