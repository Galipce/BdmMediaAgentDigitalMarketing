"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  MEDIA_KIND_LABELS,
  foldKey,
  formatBytes,
  formatDuration,
  type MediaItem,
  type MediaKind,
  type MediaUsage,
  type Workspace,
} from "@bdm/shared";
import { mediaApi, typeLabel, type MediaApi } from "../../lib/media-client";
import { isDenied } from "../../lib/workspaces-client";
import { Alert, primaryButton, secondaryButton, ui } from "../ui";
import { MediaUpload } from "./media-upload";
import { MediaDetail } from "./media-detail";

/* Spec 0017: the Medya tab of every company (C-7) — the list newest first with name/tag search and a
   type filter (R-5), the space used, the upload screen and a file's page. Editors and managers upload
   and edit, only managers delete, viewers read and download (R-2; the server decides). */

type View = { name: "list" } | { name: "upload" } | { name: "detail"; id: string };
type ListState =
  | { status: "loading" }
  | { status: "ready"; items: MediaItem[]; usage: MediaUsage }
  | { status: "error"; message: string };
type Filter = MediaKind | "all";

interface MediaPanelProps {
  workspace: Workspace;
  onDenied?: () => void;
  api?: MediaApi;
}

/** "3,2 / 20 GB" */
export function usageText(usage: MediaUsage): string {
  const gb = 1024 * 1024 * 1024;
  const used = (usage.usedBytes / gb).toFixed(1).replace(".", ",");
  return `${used} / ${Math.round(usage.limitBytes / gb)} GB`;
}


const FILTERS: Filter[] = ["all", "image", "video"];
const FILTER_LABELS: Record<Filter, string> = { all: "Tümü", image: "Görsel", video: "Video" };

export function MediaPanel({ workspace, onDenied, api = mediaApi }: MediaPanelProps) {
  const wsId = workspace.id;
  const canWrite = workspace.role === "manager" || workspace.role === "editor";
  const canDelete = workspace.role === "manager";
  const [view, setView] = useState<View>({ name: "list" });
  const [list, setList] = useState<ListState>({ status: "loading" });
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  // VERIFY r1 UI-2: where the keyboard goes once the list is drawn again — the title after coming back
  // from a file or the upload screen, the search box after "Filtreleri temizle"
  const [landing, setLanding] = useState<"title" | "search" | null>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!landing || view.name !== "list") return;
    (landing === "title" ? titleRef.current : searchRef.current)?.focus();
    setLanding(null);
  }, [landing, view]);

  const load = useCallback(
    async (quiet = false) => {
      if (!quiet) setList({ status: "loading" });
      const res = await api.list(wsId);
      if (res.ok) setList({ status: "ready", items: res.data.items, usage: res.data.usage });
      else if (isDenied(res) && res.code === "WORKSPACE_NOT_FOUND") onDenied?.();
      else if (!quiet) setList({ status: "error", message: res.message });
    },
    [api, wsId, onDenied],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const shown = useMemo(() => {
    if (list.status !== "ready") return [];
    const needle = foldKey(query.trim());
    return list.items.filter(
      (i) =>
        (filter === "all" || i.kind === filter) &&
        (!needle || foldKey(i.name).includes(needle) || i.tags.some((t) => foldKey(t).includes(needle))),
    );
  }, [list, filter, query]);

  const backToList = (message?: string) => {
    setNotice(message ?? null);
    setView({ name: "list" });
    setLanding("title");
    void load(true);
  };

  if (view.name === "upload" && list.status === "ready") {
    return (
      <MediaUpload
        workspaceId={wsId}
        api={api}
        remainingBytes={Math.max(0, list.usage.limitBytes - list.usage.usedBytes)}
        onUploaded={() => void load(true)}
        onBack={() => backToList()}
      />
    );
  }

  if (view.name === "detail" && list.status === "ready") {
    const item = list.items.find((i) => i.id === view.id) ?? null;
    return (
      <MediaDetail
        workspaceId={wsId}
        item={item}
        canWrite={canWrite}
        canDelete={canDelete}
        api={api}
        onBack={() => backToList()}
        onChanged={(next) =>
          setList((l) => (l.status === "ready" ? { ...l, items: l.items.map((i) => (i.id === next.id ? next : i)) } : l))
        }
        onDeleted={(name) => backToList(`${name} silindi.`)}
      />
    );
  }

  const ready = list.status === "ready" ? list : null;
  const searching = query.trim() !== "" || filter !== "all";

  return (
    <section aria-labelledby="media-title" style={{ display: "flex", flexDirection: "column", gap: 16, textAlign: "left" }}>
      <style>{`.bdm-media-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:0;padding:0;list-style:none}
@media (max-width: 640px){.bdm-media-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.bdm-media-head{flex-direction:column;align-items:stretch!important}}`}</style>
      <div className="bdm-media-head" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <h1 id="media-title" ref={titleRef} tabIndex={-1} style={{ margin: 0, fontSize: 28, fontWeight: 700, outline: "none" }}>Medya</h1>
        {canWrite && ready && (
          <button type="button" style={primaryButton} onClick={() => setView({ name: "upload" })}>
            Yükle
          </button>
        )}
      </div>

      {notice && (
        <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 600, color: "#6EE7B7" }}>
          {notice}
        </p>
      )}

      {list.status === "loading" && (
        <p role="status" style={{ margin: 0, color: ui.muted }}>Medya yükleniyor…</p>
      )}

      {list.status === "error" && (
        <Alert
          tone="error"
          title="Medya yüklenemedi."
          action={
            <button type="button" style={secondaryButton} onClick={() => void load()}>
              Tekrar dene
            </button>
          }
        >
          {list.message}
        </Alert>
      )}

      {ready && (
        <>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, color: ui.muted }}>
              <span>Alan kullanımı</span>
              <span data-testid="media-usage">{usageText(ready.usage)}</span>
            </div>
            <div
              role="img"
              aria-label={`${Math.round(ready.usage.limitBytes / 1024 ** 3)} GB'ın ${usageText(ready.usage).split(" / ")[0]} GB'ı kullanıldı`}
              style={{ height: 8, borderRadius: 999, background: ui.border, overflow: "hidden" }}
            >
              <div
                style={{
                  width: `${Math.min(100, (ready.usage.usedBytes / Math.max(1, ready.usage.limitBytes)) * 100)}%`,
                  height: "100%",
                  background: "#6366F1",
                }}
              />
            </div>
          </div>

          {ready.items.length === 0 ? (
            <section
              data-testid="media-empty"
              style={{
                padding: "32px 24px",
                borderRadius: 16,
                border: "1px dashed #374151",
                background: ui.panel,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                textAlign: "center",
                gap: 10,
              }}
            >
              <h2 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Henüz dosya yok</h2>
              {canWrite ? (
                <>
                  <p style={{ margin: 0, maxWidth: 460, fontSize: 15, lineHeight: 1.5, color: ui.muted }}>
                    Şirketin görsel ve videolarını buraya yükleyin. Görsel en fazla 20 MB, video en fazla 500 MB.
                  </p>
                  <button type="button" style={primaryButton} onClick={() => setView({ name: "upload" })}>
                    İlk dosyayı yükle
                  </button>
                </>
              ) : (
                <p style={{ margin: 0, fontSize: 15, color: ui.muted }}>Dosyaları bu şirketin Editörleri ve Yöneticileri yükler.</p>
              )}
            </section>
          ) : (
            <>
              <div role="search" style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: "1 1 220px" }}>
                  <label htmlFor="media-q" style={{ fontSize: 14, fontWeight: 600 }}>Ara</label>
                  <input
                    id="media-q"
                    ref={searchRef}
                    type="search"
                    value={query}
                    placeholder="Dosya adı ya da etiket"
                    onChange={(e) => setQuery(e.target.value)}
                    style={{
                      height: 44,
                      boxSizing: "border-box",
                      padding: "0 14px",
                      borderRadius: 10,
                      border: `1px solid ${ui.inputBorder}`,
                      background: ui.bg,
                      color: ui.text,
                      font: "inherit",
                      fontSize: 15,
                    }}
                  />
                </div>
                <div role="group" aria-label="Türe göre süz" style={{ display: "flex", gap: 8 }}>
                  {FILTERS.map((f) => (
                    <button
                      key={f}
                      type="button"
                      aria-pressed={filter === f}
                      onClick={() => setFilter(f)}
                      style={{
                        minHeight: 44,
                        padding: "0 14px",
                        borderRadius: 999,
                        border: `1px solid ${filter === f ? "#6366F1" : ui.inputBorder}`,
                        background: filter === f ? "#1E1B4B" : "transparent",
                        color: filter === f ? "#E0E7FF" : "#D1D5DB",
                        font: "inherit",
                        fontSize: 14,
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      {FILTER_LABELS[f]}
                    </button>
                  ))}
                </div>
              </div>
              <p role="status" data-testid="media-count" style={{ margin: 0, fontSize: 14, color: ui.muted }}>
                {shown.length} dosya
              </p>
              {shown.length === 0 && searching ? (
                <section
                  data-testid="media-no-match"
                  style={{
                    padding: "28px 24px",
                    borderRadius: 16,
                    border: "1px dashed #374151",
                    background: ui.panel,
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    textAlign: "center",
                    gap: 10,
                  }}
                >
                  <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>Bu aramayla eşleşen dosya yok</h2>
                  <p style={{ margin: 0, fontSize: 15, color: ui.muted }}>{noMatchText(query.trim(), filter)}</p>
                  <button
                    type="button"
                    style={{ ...secondaryButton, minHeight: 44 }}
                    onClick={() => {
                      setQuery("");
                      setFilter("all");
                      setLanding("search");
                    }}
                  >
                    Filtreleri temizle
                  </button>
                </section>
              ) : (
                <ul className="bdm-media-grid" data-testid="media-grid">
                  {shown.map((item) => (
                    <MediaCard key={item.id} item={item} onOpen={() => setView({ name: "detail", id: item.id })} />
                  ))}
                </ul>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}

function noMatchText(query: string, filter: Filter): string {
  if (query && filter !== "all") return `"${query}" araması ${MEDIA_KIND_LABELS[filter]} türünde hiçbir dosyayla eşleşmedi.`;
  if (query) return `"${query}" araması hiçbir dosyayla eşleşmedi.`;
  return `${FILTER_LABELS[filter]} türünde dosya yok.`;
}

function MediaCard({ item, onOpen }: { item: MediaItem; onOpen: () => void }) {
  const meta = [typeLabel(item), formatBytes(item.sizeBytes), ...(item.tags.length ? [item.tags.join(", ")] : [])].join(" · ");
  return (
    <li style={{ borderRadius: 12, background: ui.surface, border: `1px solid ${ui.border}`, overflow: "hidden" }}>
      {item.kind === "image" && item.previewUrl ? (
        <img
          src={item.previewUrl}
          alt={item.name}
          style={{ display: "block", width: "100%", aspectRatio: "4 / 3", objectFit: "cover", background: "#1E293B" }}
        />
      ) : (
        <div
          aria-hidden="true"
          style={{
            width: "100%",
            aspectRatio: "4 / 3",
            background: item.kind === "video" ? "#1E1B4B" : "#1E293B",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 8,
            color: "#C7D2FE",
            fontSize: 13,
            fontWeight: 600,
          }}
        >
          {item.kind === "video" ? (
            <>
              <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <polygon points="8,5 19,12 8,19" />
              </svg>
              {item.durationSeconds !== null ? formatDuration(item.durationSeconds) : "Video"}
            </>
          ) : (
            "Görsel"
          )}
        </div>
      )}
      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 4 }}>
        <a
          href={`#medya-${item.id}`}
          onClick={(e) => {
            e.preventDefault();
            onOpen();
          }}
          style={{ fontSize: 14, fontWeight: 600, color: ui.text, textDecoration: "none", overflowWrap: "anywhere" }}
        >
          {item.name}
        </a>
        <span style={{ fontSize: 12, color: ui.muted }}>
          {meta}
          {item.kind === "video" && item.durationSeconds !== null ? (
            <span className="bdm-sr">{`, süre ${formatDuration(item.durationSeconds)}`}</span>
          ) : null}
        </span>
      </div>
    </li>
  );
}

