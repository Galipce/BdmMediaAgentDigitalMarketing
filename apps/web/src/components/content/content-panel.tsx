"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CONTENT_KIND_LABELS, type ContentItem, type MediaItem, type PublicationState, type Workspace } from "@bdm/shared";
import { formatDateTime } from "../../lib/brands-client";
import { aiPicture, contentApi, type ChannelsResponse, type ContentApi } from "../../lib/content-client";
import { mediaApi, type MediaApi } from "../../lib/media-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, primaryButton, secondaryButton, ui } from "../ui";
import { BrandVoice } from "./brand-voice";
import { ContentEditor } from "./content-editor";

/* Spec 0023 (design `Main`): the İçerik tab of every company — drafts and shares newest first with each
   channel's state (R-11). Editors and managers start and open drafts; a viewer reads. The list only
   reads (plan M-3): the states it shows are derived by the server, nothing is advanced from here. */

type View = { name: "list" } | { name: "editor"; item: ContentItem | null } | { name: "voice" };

const STATE_TEXT: Record<PublicationState, { text: string; fg: string }> = {
  publishing: { text: "Paylaşılıyor…", fg: "#A5B4FC" },
  published: { text: "Paylaşıldı", fg: "#6EE7B7" },
  failed: { text: "Başarısız", fg: "#FCA5A5" },
  unknown: { text: "Sonuç bilinmiyor", fg: "#FCD34D" },
  expired: { text: "Süresi doldu", fg: "#FCA5A5" },
};
const CHANNEL_NAMES = { ig: "Instagram", fb: "Facebook" } as const;

interface ContentPanelProps {
  workspace: Workspace;
  onDenied?: () => void;
  api?: ContentApi;
  media_api?: MediaApi;
  picture?: typeof aiPicture;
}

export function ContentPanel({ workspace, onDenied, api = contentApi, media_api = mediaApi, picture = aiPicture }: ContentPanelProps) {
  const canWrite = workspace.role === "manager" || workspace.role === "editor";
  const [view, setView] = useState<View>({ name: "list" });
  const [items, setItems] = useState<ContentItem[] | null>(null);
  const [media, setMedia] = useState<MediaItem[]>([]);
  const [channels, setChannels] = useState<ChannelsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [list, lib, ch] = await Promise.all([api.list(workspace.id), media_api.list(workspace.id), api.channels(workspace.id)]);
    if (!list.ok) {
      if (isDenied(list) && list.code === "WORKSPACE_NOT_FOUND") return onDenied?.();
      return setError(list.message);
    }
    setItems(list.data.items);
    if (lib.ok) setMedia(lib.data.items);
    if (ch.ok) setChannels(ch.data);
  }, [api, media_api, workspace.id, onDenied]);

  useEffect(() => {
    void load();
  }, [load]);

  if (view.name === "voice") return <BrandVoice workspace={workspace} api={api} onBack={() => setView({ name: "list" })} />;
  if (view.name === "editor")
    return (
      <ContentEditor
        workspace={workspace}
        item={view.item}
        media={media}
        channels={channels}
        api={api}
        media_api={media_api}
        picture={picture}
        onBack={() => {
          setView({ name: "list" });
          void load();
        }}
        onSaved={() => undefined}
        onDeleted={() => {
          setView({ name: "list" });
          void load();
        }}
      />
    );

  const names = new Map(media.map((m) => [m.id, m.name]));
  return (
    <section aria-labelledby="content-title" data-testid="content-panel" style={{ display: "grid", gap: 20 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-end", gap: 12 }}>
        <div style={{ display: "grid", gap: 6 }}>
          <h2 id="content-title" style={{ margin: 0, fontSize: 24 }}>İçerik</h2>
          <p style={{ margin: 0, color: ui.muted, fontSize: 14 }}>Medyadan seç, not yaz; AI açıklamayı hazırlar, sen kontrol edip paylaşırsın.</p>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button type="button" style={secondaryButton} onClick={() => setView({ name: "voice" })}>Marka sesi</button>
          {canWrite && (
            <button type="button" style={primaryButton} onClick={() => setView({ name: "editor", item: null })}>+ Yeni içerik</button>
          )}
        </div>
      </div>
      {error && <Alert tone="error" title="İçerik yüklenemedi">{error}</Alert>}
      {items === null && !error && <p role="status" style={{ margin: 0, color: ui.muted }}>Yükleniyor…</p>}
      {items !== null && items.length === 0 && (
        <div data-testid="content-empty" style={{ padding: 24, borderRadius: 12, border: `1px solid ${ui.border}`, background: ui.panel, display: "grid", gap: 6 }}>
          <strong>Henüz içerik yok</strong>
          <span style={{ color: ui.muted, fontSize: 14 }}>Medyadan bir fotoğraf ya da video seçip ilk içeriğini hazırla.</span>
        </div>
      )}
      {items !== null && items.length > 0 && (
        <ul aria-label="İçerikler" style={{ margin: 0, padding: 0, listStyle: "none", border: `1px solid ${ui.border}`, borderRadius: 12, overflow: "hidden", background: ui.panel }}>
          {items.map((it) => (
            <li key={it.id} data-testid="content-row" style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center", padding: "14px 18px", borderBottom: `1px solid ${ui.border}` }}>
              <span style={{ padding: "4px 10px", borderRadius: 999, background: ui.border, fontSize: 12, fontWeight: 600 }}>{CONTENT_KIND_LABELS[it.kind]}</span>
              <div style={{ flex: "1 1 280px", minWidth: 0, display: "grid", gap: 4 }}>
                <span style={{ fontSize: 14, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {it.kind === "story" ? `Hikâye (metin yok) · ${names.get(it.mediaIds[0]!) ?? "medya"}` : it.caption || "Taslak — AI henüz hazırlamadı"}
                </span>
                <span style={{ fontSize: 12, color: ui.muted }}>
                  {it.status === "approved" ? "Paylaşıldı" : "Taslak"} · {it.createdByEmail} · {formatDateTime(it.createdAt)}
                </span>
              </div>
              <div style={{ display: "grid", gap: 4, fontSize: 13 }}>
                {it.channels.map((c) => {
                  const pub = it.publications.find((p) => p.channel === c);
                  const s = pub ? STATE_TEXT[pub.state] : { text: "Taslak", fg: ui.muted };
                  return (
                    <span key={c} style={{ display: "flex", gap: 8 }}>
                      <span style={{ color: ui.muted, width: 74 }}>{CHANNEL_NAMES[c]}</span>
                      <span style={{ color: s.fg }}>{s.text}</span>
                    </span>
                  );
                })}
              </div>
              <button type="button" style={{ ...secondaryButton, minHeight: 40 }} onClick={() => setView({ name: "editor", item: it })}
                aria-label={`${CONTENT_KIND_LABELS[it.kind]} içeriğini aç`}>
                Aç
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
