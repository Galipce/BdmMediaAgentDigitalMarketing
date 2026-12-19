"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  CAROUSEL_MAX,
  CONTENT_AI_IMAGES_MAX,
  CONTENT_KIND_LABELS,
  CONTENT_KIND_RULES,
  CONTENT_KINDS,
  CONTENT_NOTE_MAX,
  CONTENT_TEXT_MAX,
  finalText,
  kindMediaOk,
  normalizeHashtags,
  type ContentChannel,
  type ContentItem,
  type ContentKind,
  type MediaItem,
  type Workspace,
} from "@bdm/shared";
import { aiPicture, contentApi, type ChannelsResponse, type ContentApi } from "../../lib/content-client";
import { mediaApi, type MediaApi } from "../../lib/media-client";
import { Alert, inputStyle, primaryButton, secondaryButton, ui } from "../ui";
import { MediaPicker } from "./media-picker";
import { PublicationStatus } from "./publication-status";
import { ShareDialog } from "./share-dialog";

/* Spec 0023 (design `Editor`): a new or existing draft — kind, media in order, a short note, channels,
   "AI ile hazırla", and the caption and hashtags to check and edit. Editors and managers write; a viewer
   sees the same screen read-only. Sharing (slice 2) is not here yet. Results are announced in a status
   region, failures in an alert. Slice 2a: the manager's "Paylaş…" (approval window), then one card per
   channel; while a channel is publishing the screen moves it forward every 20 s (plan M-3: editors and
   managers ask the server to advance, a viewer only reads). */

const CHANNEL_LABELS: Record<ContentChannel, string> = { ig: "Instagram", fb: "Facebook sayfası" };
const MAX_MEDIA: Record<ContentKind, number> = { post: 1, carousel: CAROUSEL_MAX, reels: 1, story: 1 };

interface ContentEditorProps {
  workspace: Workspace;
  item: ContentItem | null;
  media: MediaItem[];
  channels: ChannelsResponse | null;
  api?: ContentApi;
  media_api?: MediaApi;
  picture?: typeof aiPicture;
  onBack: () => void;
  onSaved: (item: ContentItem) => void;
  onDeleted: () => void;
  pollMs?: number;
}

export function ContentEditor({
  workspace,
  item,
  media,
  channels,
  api = contentApi,
  media_api = mediaApi,
  picture = aiPicture,
  onBack,
  onSaved,
  onDeleted,
  pollMs = 20000,
}: ContentEditorProps) {
  const [kind, setKind] = useState<ContentKind>(item?.kind ?? "post");
  const [mediaIds, setMediaIds] = useState<string[]>(item?.mediaIds ?? []);
  const [note, setNote] = useState(item?.note ?? "");
  const [chosen, setChosen] = useState<ContentChannel[]>(item?.channels ?? []);
  const [caption, setCaption] = useState(item?.caption ?? "");
  const [tagsText, setTagsText] = useState((item?.hashtags ?? []).join(" "));
  const [current, setCurrent] = useState<ContentItem | null>(item);
  const canWrite = (workspace.role === "manager" || workspace.role === "editor") && (current?.status ?? "draft") === "draft";
  const [live, setLive] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"save" | "ai" | "delete" | "share" | "pub" | null>(null);
  const [sharing, setSharing] = useState(false);
  const isManager = workspace.role === "manager";
  const isWriter = workspace.role === "manager" || workspace.role === "editor";
  const [confirmOverwrite, setConfirmOverwrite] = useState(false);
  const titleRef = useRef<HTMLHeadingElement>(null);

  const byId = new Map(media.map((m) => [m.id, m]));
  const chosenMedia = mediaIds.map((id) => byId.get(id)).filter((m): m is MediaItem => m !== undefined);
  const kindOk = kindMediaOk(kind, chosenMedia);
  const hashtags = normalizeHashtags(tagsText.split(/[\s,]+/).filter(Boolean));
  const text = finalText(kind, caption, hashtags);
  const textTooLong = text.length > CONTENT_TEXT_MAX;
  const dirty =
    !current ||
    current.kind !== kind ||
    current.note !== note ||
    current.caption !== caption ||
    current.mediaIds.join() !== mediaIds.join() ||
    current.channels.join() !== chosen.join() ||
    current.hashtags.join(" ") !== hashtags.join(" ");

  const pickKind = (k: ContentKind) => {
    setKind(k);
    if (mediaIds.length > MAX_MEDIA[k]) setMediaIds(mediaIds.slice(0, MAX_MEDIA[k]));
  };
  const toggleChannel = (c: ContentChannel) =>
    setChosen(chosen.includes(c) ? chosen.filter((x) => x !== c) : (["ig", "fb"] as const).filter((x) => x === c || chosen.includes(x)));

  const save = async (): Promise<ContentItem | null> => {
    setBusy("save");
    setError(null);
    const input = { kind, mediaIds, channels: chosen, note, caption, hashtags };
    const res = current ? await api.update(workspace.id, current.id, input) : await api.create(workspace.id, input);
    setBusy(null);
    if (!res.ok) {
      setError(res.message);
      return null;
    }
    setCurrent(res.data.item);
    setTagsText(res.data.item.hashtags.join(" "));
    onSaved(res.data.item);
    setLive("Taslak kaydedildi.");
    return res.data.item;
  };

  const prepare = async (overwrite: boolean) => {
    setConfirmOverwrite(false);
    let draft = current;
    if (!draft || dirty) {
      draft = await save();
      if (!draft) return;
    }
    setBusy("ai");
    setError(null);
    setLive("AI taslağı hazırlıyor…");
    const pictures: string[] = [];
    for (const m of chosenMedia.slice(0, CONTENT_AI_IMAGES_MAX)) {
      const link = await media_api.links(workspace.id, m.id);
      if (!link.ok) continue;
      const pic = await picture(link.data.viewUrl, m.kind);
      if (pic) pictures.push(pic);
    }
    const res = await api.prepare(workspace.id, draft.id, pictures, overwrite);
    setBusy(null);
    if (!res.ok) {
      setLive("");
      if (res.code === "CONTENT_OVERWRITE_CONFIRM") return setConfirmOverwrite(true);
      return setError(res.message);
    }
    setCurrent(res.data.item);
    setCaption(res.data.item.caption);
    setTagsText(res.data.item.hashtags.join(" "));
    onSaved(res.data.item);
    setLive(`AI taslağı hazırladı. Bugün ${res.data.remainingToday} hak kaldı.`);
  };

  const publishing = current?.publications.some((p) => p.state === "publishing") ?? false;
  useEffect(() => {
    if (!current || !publishing) return;
    const id = current.id;
    const timer = setInterval(() => {
      void (isWriter ? api.advance(workspace.id, id) : api.get(workspace.id, id)).then((res) => {
        if (!res.ok) return;
        setCurrent(res.data.item);
        onSaved(res.data.item);
        if (!res.data.item.publications.some((p) => p.state === "publishing")) setLive("Paylaşım tamamlandı.");
      });
    }, pollMs);
    return () => clearInterval(timer);
  }, [current, publishing, isWriter, api, workspace.id, pollMs, onSaved]);

  const share = async () => {
    if (!current) return;
    setBusy("share");
    setError(null);
    const res = await api.share(workspace.id, current.id, current.version);
    setBusy(null);
    setSharing(false);
    if (!res.ok) {
      if (res.code === "CONTENT_CHANGED") {
        const fresh = await api.get(workspace.id, current.id);
        if (fresh.ok) {
          setCurrent(fresh.data.item);
          setCaption(fresh.data.item.caption);
          setTagsText(fresh.data.item.hashtags.join(" "));
        }
      }
      return setError(res.message);
    }
    setCurrent(res.data.item);
    onSaved(res.data.item);
    setFocusTitle(true); // review round 1 L-3: the Paylaş button is gone; focus moves to the heading
    const states = res.data.item.publications.map((p) => p.state);
    setLive(states.every((s) => s === "published") ? "Paylaşıldı." : "Paylaşım başladı; durum güncelleniyor.");
  };

  const retry = async (channel: ContentChannel, confirmChecked: boolean) => {
    if (!current) return;
    setBusy("pub");
    const res = await api.retry(workspace.id, current.id, channel, confirmChecked);
    setBusy(null);
    if (!res.ok) return setError(res.message);
    setCurrent(res.data.item);
    setLive("Yeniden denendi.");
  };

  const markPublished = async (channel: ContentChannel) => {
    if (!current) return;
    setBusy("pub");
    const res = await api.markPublished(workspace.id, current.id, channel);
    setBusy(null);
    if (!res.ok) return setError(res.message);
    setCurrent(res.data.item);
    setLive("Paylaşıldı olarak işaretlendi.");
  };

  const remove = async () => {
    if (!current) return onBack();
    setBusy("delete");
    const res = await api.remove(workspace.id, current.id);
    setBusy(null);
    if (!res.ok) return setError(res.message);
    onDeleted();
  };

  const [focusTitle, setFocusTitle] = useState(false);
  useEffect(() => {
    if (!focusTitle) return;
    titleRef.current?.focus();
    setFocusTitle(false);
  }, [focusTitle]);

  const section: React.CSSProperties = { display: "grid", gap: 10 };
  const h2: React.CSSProperties = { margin: 0, fontSize: 14, fontWeight: 600, color: "#D1D5DB" };

  return (
    <section aria-labelledby="ce-title" data-testid="content-editor" style={{ display: "grid", gap: 20 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div style={{ display: "grid", gap: 6 }}>
          <button type="button" onClick={onBack} style={{ ...secondaryButton, justifySelf: "start", minHeight: 36 }}>
            ← İçerik
          </button>
          <h2 id="ce-title" ref={titleRef} tabIndex={-1} style={{ margin: 0, fontSize: 24 }}>
            {current ? (current.status === "approved" ? "Paylaşılan içerik" : "Taslak") : "Yeni içerik"}
          </h2>
        </div>
        {canWrite && (
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            {isManager && current && (
              <button type="button" style={primaryButton} disabled={busy !== null || dirty || !kindOk || chosen.length === 0 || textTooLong}
                onClick={() => setSharing(true)} title={dirty ? "Önce kaydedin" : undefined}>
                Paylaş…
              </button>
            )}
            {!isManager && current && <span style={{ alignSelf: "center", fontSize: 13, color: ui.muted }}>Yönetici onayı bekliyor</span>}
            <button type="button" style={secondaryButton} disabled={busy !== null} onClick={() => void remove()}>
              {current ? "Taslağı sil" : "Vazgeç"}
            </button>
            <button type="button" style={primaryButton} disabled={busy !== null || !kindOk || chosen.length === 0 || textTooLong} onClick={() => void save()}>
              {busy === "save" ? "Kaydediliyor…" : "Kaydet"}
            </button>
          </div>
        )}
        {isManager && current && current.status === "approved" && current.deletable && (
          <button type="button" style={secondaryButton} disabled={busy !== null} onClick={() => void remove()}>
            {busy === "delete" ? "Siliniyor…" : "Sil"}
          </button>
        )}
      </div>
      <div role="status" data-testid="ce-live" style={{ fontSize: 13, color: "#6EE7B7", minHeight: 18 }}>{live}</div>
      {error && <div data-testid="ce-alert"><Alert tone="error" title="İşlem tamamlanamadı">{error}</Alert></div>}
      {sharing && current && (
        <ShareDialog
          kind={current.kind}
          channels={current.channels.map((c) => ({ channel: c, label: channels?.channels[c].label ?? null }))}
          mediaNames={chosenMedia.map((m) => m.name)}
          text={finalText(current.kind, current.caption, current.hashtags)}
          busy={busy === "share"}
          onCancel={() => setSharing(false)}
          onConfirm={() => void share()}
        />
      )}
      {current && current.status === "approved" && (
        <PublicationStatus publications={current.publications} canAct={isManager} busy={busy !== null}
          onRetry={(c, ok) => void retry(c, ok)} onMarkPublished={(c) => void markPublished(c)} />
      )}
      {confirmOverwrite && (
        <div role="alertdialog" aria-labelledby="ow-title" aria-describedby="ow-desc" data-testid="ce-overwrite" style={{ display: "grid", gap: 10, padding: 16, borderRadius: 12, border: `1px solid ${ui.inputBorder}`, background: ui.surface }}>
          <strong id="ow-title">Metni elle değiştirdiniz.</strong>
          <span id="ow-desc" style={{ fontSize: 14, color: "#D1D5DB" }}>AI ile yeniden hazırlamak değişikliklerinizi siler.</span>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" style={secondaryButton} onClick={() => setConfirmOverwrite(false)}>Vazgeç</button>
            <button type="button" style={primaryButton} onClick={() => void prepare(true)}>Yine de hazırla</button>
          </div>
        </div>
      )}
      <div className="ce-grid" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 380px), 1fr))", gap: 24 }}>
        <div style={{ display: "grid", gap: 20, alignContent: "start" }}>
          <div style={section}>
            <h3 id="ce-kind" style={h2}>1. Tür</h3>
            <div role="radiogroup" aria-labelledby="ce-kind" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 10 }}>
              {CONTENT_KINDS.map((k) => (
                <button key={k} type="button" role="radio" aria-checked={kind === k} disabled={!canWrite}
                  onClick={() => pickKind(k)}
                  style={{ minHeight: 60, padding: "8px 12px", borderRadius: 10, textAlign: "left", font: "inherit", color: ui.text,
                    border: `1px solid ${kind === k ? ui.primary : ui.inputBorder}`, background: kind === k ? "#1E1B4B" : ui.surface, display: "grid", gap: 2 }}>
                  <span style={{ fontSize: 14, fontWeight: 600 }}>{CONTENT_KIND_LABELS[k]}</span>
                  <span style={{ fontSize: 12, color: ui.muted }}>{CONTENT_KIND_RULES[k]}</span>
                </button>
              ))}
            </div>
          </div>
          <div style={section}>
            <h3 style={h2}>2. Medya</h3>
            <MediaPicker media={media} selected={mediaIds} max={MAX_MEDIA[kind]} onChange={setMediaIds} disabled={!canWrite} />
            {mediaIds.length > 0 && !kindOk && (
              <p data-testid="ce-kind-hint" style={{ margin: 0, color: ui.errorFg, fontSize: 13 }}>
                Seçilen medya bu türe uymuyor: {CONTENT_KIND_LABELS[kind]} {CONTENT_KIND_RULES[kind]} alır.
              </p>
            )}
          </div>
          <label htmlFor="ce-note" style={{ display: "grid", gap: 8, fontSize: 14, fontWeight: 600, color: "#D1D5DB" }}>
            3. Kısa not (isteğe bağlı)
            <textarea id="ce-note" rows={2} value={note} maxLength={CONTENT_NOTE_MAX} readOnly={!canWrite} onChange={(e) => setNote(e.target.value)}
              style={{ ...inputStyle(false), resize: "vertical", fontSize: 14, fontWeight: 400 }} />
            <span style={{ fontSize: 12, color: ui.muted, fontWeight: 400, justifySelf: "end" }}>{note.length} / {CONTENT_NOTE_MAX}</span>
          </label>
          <fieldset style={{ border: 0, margin: 0, padding: 0, display: "grid", gap: 10 }}>
            <legend style={{ ...h2, marginBottom: 10 }}>4. Kanallar</legend>
            {(["ig", "fb"] as const).map((c) => {
              const a = channels?.channels[c];
              const reason = a?.reason ? channels?.reasons[a.reason] ?? null : null;
              const off = !a?.available;
              return (
                <label key={c} style={{ display: "grid", gap: 4, padding: "10px 14px", borderRadius: 10, border: `1px solid ${chosen.includes(c) ? ui.primary : ui.inputBorder}`, fontSize: 14 }}>
                  <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <input type="checkbox" checked={chosen.includes(c)} disabled={!canWrite || (off && !chosen.includes(c))}
                      onChange={() => toggleChannel(c)} aria-describedby={reason ? `ce-ch-${c}` : undefined} style={{ width: 18, height: 18 }} />
                    {CHANNEL_LABELS[c]} {a?.label && <span style={{ color: ui.muted }}>{a.label}</span>}
                  </span>
                  {reason && <span id={`ce-ch-${c}`} data-testid={`ce-ch-${c}`} style={{ fontSize: 12, color: off ? ui.errorFg : ui.muted }}>{reason}</span>}
                </label>
              );
            })}
          </fieldset>
          {canWrite && kind !== "story" && (
            <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
              <button type="button" style={{ ...primaryButton, background: "#4338CA" }} disabled={busy !== null || !kindOk || chosen.length === 0}
                onClick={() => void prepare(false)}>
                {busy === "ai" ? "AI hazırlıyor…" : "AI ile hazırla"}
              </button>
              <span style={{ fontSize: 13, color: ui.muted }}>Marka sesi kullanılır · günde 30 hak</span>
            </div>
          )}
        </div>
        <aside aria-labelledby="ce-draft" style={{ display: "grid", gap: 12, alignContent: "start", padding: 18, borderRadius: 12, border: `1px solid ${ui.border}`, background: ui.panel }}>
          <h3 id="ce-draft" style={{ margin: 0, fontSize: 15 }}>{kind === "story" ? "Hikâye" : "AI taslağı"}</h3>
          {kind === "story" ? (
            <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>Hikâyede metin yoktur; yalnızca medya paylaşılır.</p>
          ) : (
            <>
              <label htmlFor="ce-caption" style={{ display: "grid", gap: 6, fontSize: 13, color: "#D1D5DB" }}>
                Açıklama
                <textarea id="ce-caption" rows={9} value={caption} readOnly={!canWrite} onChange={(e) => setCaption(e.target.value)}
                  style={{ ...inputStyle(textTooLong), resize: "vertical", fontSize: 14, lineHeight: 1.5 }} />
              </label>
              <label htmlFor="ce-tags" style={{ display: "grid", gap: 6, fontSize: 13, color: "#D1D5DB" }}>
                Etiketler ({hashtags.length} / 30)
                <input id="ce-tags" value={tagsText} readOnly={!canWrite} onChange={(e) => setTagsText(e.target.value)}
                  placeholder="#menemen #kahvaltı" style={{ ...inputStyle(hashtags.length > 30), fontSize: 14 }} />
              </label>
              <span data-testid="ce-count" style={{ fontSize: 12, color: textTooLong ? ui.errorFg : ui.muted, justifySelf: "end" }}>
                {text.length} / {CONTENT_TEXT_MAX.toLocaleString("tr-TR")}
              </span>
            </>
          )}
        </aside>
      </div>
    </section>
  );
}
