"use client";

import React, { useEffect, useRef, useState } from "react";
import { MEDIA_MESSAGES, formatBytes, mediaUploadProblem, type MediaUploadInput } from "@bdm/shared";
import type { MediaApi } from "../../lib/media-client";
import { primaryButton, secondaryButton, ui } from "../ui";

/* Spec 0017 — "Dosya yükle": a file button (keyboard) and a drop area (an extra), then one row per file:
   progress → Yüklendi, or why it was not uploaded; a lost connection can be tried again (AC-1, AC-2,
   AC-6). Files go one after another; the screen checks first, the server decides. */

type Row =
  | { id: number; name: string; size: number; state: "uploading"; percent: number }
  | { id: number; name: string; size: number; state: "done" }
  | { id: number; name: string; size: number; state: "rejected"; message: string }
  | { id: number; name: string; size: number; state: "network"; file: File };

interface MediaUploadProps {
  workspaceId: string;
  api: MediaApi;
  remainingBytes: number;
  onUploaded: () => void;
  onBack: () => void;
}

const ACCEPT = "image/jpeg,image/png,image/webp,video/mp4,video/quicktime,.jpg,.jpeg,.png,.webp,.mp4,.mov";

export function MediaUpload({ workspaceId, api, remainingBytes, onUploaded, onBack }: MediaUploadProps) {
  const input = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  // VERIFY r1 UI-2: the keyboard lands on this screen's title, not back at the top of the page
  useEffect(() => heading.current?.focus(), []);
  const [rows, setRows] = useState<Row[]>([]);
  const [remaining, setRemaining] = useState(remainingBytes);
  const [dragging, setDragging] = useState(false);
  const nextId = useRef(1);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const left = useRef(remainingBytes);

  const update = (id: number, row: Row) => setRows((rs) => rs.map((r) => (r.id === id ? row : r)));

  const send = async (id: number, file: File) => {
    const base = { id, name: file.name, size: file.size };
    const problem = mediaUploadProblem(file, left.current);
    if (problem) return update(id, { ...base, state: "rejected", message: problem.message });
    update(id, { ...base, state: "uploading", percent: 0 });
    const facts = await api.probe(file);
    const body: MediaUploadInput = {
      name: file.name.slice(0, 120) || "dosya",
      sizeBytes: file.size,
      contentType: file.type as MediaUploadInput["contentType"],
      ...facts,
    };
    const started = await api.start(workspaceId, body);
    if (!started.ok) {
      if (started.offline) return update(id, { ...base, state: "network", file });
      return update(id, { ...base, state: "rejected", message: started.message });
    }
    left.current -= file.size;
    setRemaining(left.current);
    let last = -1;
    const put = await api.put(started.data.upload.url, started.data.upload.headers, file, (percent) => {
      if (percent - last >= 5 || percent === 100) {
        last = percent;
        update(id, { ...base, state: "uploading", percent });
      }
    });
    if (put !== "done") {
      // review F-3: the uploader gives its half-done upload back at once (the server's 24-hour clean-up
      // stays the fallback when this does not get through); the next try starts over
      await api.remove(workspaceId, started.data.item.id);
      left.current += file.size;
      setRemaining(left.current);
      return update(id, { ...base, state: "network", file });
    }
    const done = await api.complete(workspaceId, started.data.item.id);
    if (!done.ok) {
      left.current += file.size;
      setRemaining(left.current);
      if (done.offline) return update(id, { ...base, state: "network", file });
      return update(id, { ...base, state: "rejected", message: done.message });
    }
    update(id, { ...base, state: "done" });
    onUploaded();
  };

  const add = (files: File[]) => {
    for (const file of files) {
      const id = nextId.current++;
      setRows((rs) => [...rs, { id, name: file.name, size: file.size, state: "uploading", percent: 0 }]);
      queue.current = queue.current.then(() => send(id, file));
    }
  };

  const retry = (row: Extract<Row, { state: "network" }>) => {
    update(row.id, { id: row.id, name: row.name, size: row.size, state: "uploading", percent: 0 });
    queue.current = queue.current.then(() => send(row.id, row.file));
  };

  return (
    <section aria-labelledby="upload-title" style={{ display: "flex", flexDirection: "column", gap: 16, textAlign: "left" }}>
      <a
        href="#medya"
        onClick={(e) => {
          e.preventDefault();
          onBack();
        }}
        style={{ fontSize: 14, fontWeight: 600, color: ui.link }}
      >
        ‹ Medyaya dön
      </a>
      <h1 id="upload-title" ref={heading} tabIndex={-1} style={{ margin: 0, fontSize: 24, fontWeight: 700, outline: "none" }}>Dosya yükle</h1>
      <section
        aria-label="Dosya seç"
        data-testid="drop-zone"
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          add([...(e.dataTransfer?.files ?? [])]);
        }}
        style={{
          padding: "32px 24px",
          borderRadius: 16,
          border: `2px dashed ${dragging ? "#6366F1" : "#4B5563"}`,
          background: ui.panel,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          gap: 10,
        }}
      >
        <p style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>Dosyaları buraya bırakın</p>
        <p style={{ margin: 0, fontSize: 14, color: ui.muted }}>ya da</p>
        <button type="button" style={primaryButton} onClick={() => input.current?.click()}>
          Dosya seç
        </button>
        <input
          ref={input}
          id="media-file"
          type="file"
          multiple
          accept={ACCEPT}
          tabIndex={-1}
          aria-hidden="true"
          style={{ display: "none" }}
          onChange={(e) => {
            add([...(e.target.files ?? [])]);
            e.target.value = "";
          }}
        />
        <p data-testid="upload-limits" style={{ margin: 0, fontSize: 13, lineHeight: 1.5, color: ui.muted }}>
          JPG, PNG, WebP en fazla 20 MB · MP4, MOV en fazla 500 MB · kalan alan {formatBytes(remaining)}
        </p>
      </section>
      {rows.length > 0 && (
        <ul aria-label="Yüklemeler" style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
          {rows.map((row) => (
            <UploadRow key={row.id} row={row} onRetry={retry} />
          ))}
        </ul>
      )}
      <p style={{ margin: 0, fontSize: 13, color: ui.muted }}>Alan dolduğunda: "{MEDIA_MESSAGES.quotaFull}"</p>
    </section>
  );
}

function UploadRow({ row, onRetry }: { row: Row; onRetry: (row: Extract<Row, { state: "network" }>) => void }) {
  const box: React.CSSProperties = { padding: "14px 16px", borderRadius: 12, background: ui.surface, border: `1px solid ${ui.border}` };
  if (row.state === "uploading") {
    return (
      <li style={{ ...box, display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, fontSize: 14 }}>
          <span style={{ fontWeight: 600, overflowWrap: "anywhere" }}>{row.name}</span>
          <span style={{ color: ui.muted, whiteSpace: "nowrap" }}>{formatBytes(row.size)}</span>
        </div>
        <div
          role="progressbar"
          aria-label={`${row.name} yükleniyor`}
          aria-valuenow={row.percent}
          aria-valuemin={0}
          aria-valuemax={100}
          style={{ height: 8, borderRadius: 999, background: ui.border, overflow: "hidden" }}
        >
          <div style={{ width: `${row.percent}%`, height: "100%", background: "#6366F1" }} />
        </div>
        <p role="status" style={{ margin: 0, fontSize: 13, color: ui.muted }}>Yükleniyor… %{row.percent}</p>
      </li>
    );
  }
  if (row.state === "done") {
    return (
      <li style={{ ...box, border: "1px solid #16A34A", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <span style={{ fontSize: 14, fontWeight: 600, overflowWrap: "anywhere" }}>{row.name}</span>
        <span
          role="status"
          style={{
            display: "inline-flex",
            alignItems: "center",
            padding: "3px 10px",
            borderRadius: 999,
            background: "#14532D",
            border: "1px solid #16A34A",
            color: "#BBF7D0",
            fontSize: 12,
            fontWeight: 700,
          }}
        >
          <span className="bdm-sr">{row.name} </span>Yüklendi
        </span>
      </li>
    );
  }
  const failed: React.CSSProperties = { ...box, background: ui.errorBg, border: `1px solid ${ui.errorBd}` };
  const title = <span style={{ fontSize: 14, fontWeight: 600, color: ui.errorFg, overflowWrap: "anywhere" }}>{row.name} — yüklenmedi</span>;
  if (row.state === "network") {
    return (
      <li style={{ listStyle: "none" }}>
        <div role="alert" style={{ ...failed, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {title}
            <span style={{ fontSize: 13, color: ui.errorFg }}>{MEDIA_MESSAGES.network}</span>
          </span>
          <button
            type="button"
            aria-label={`Tekrar dene: ${row.name}`}
            style={{ ...secondaryButton, minHeight: 44, fontSize: 14 }}
            onClick={() => onRetry(row)}
          >
            Tekrar dene
          </button>
        </div>
      </li>
    );
  }
  return (
    <li style={{ listStyle: "none" }}>
      <div role="alert" style={{ ...failed, display: "flex", flexDirection: "column", gap: 4 }}>
        {title}
        <span style={{ fontSize: 13, color: ui.errorFg }}>{row.message}</span>
      </div>
    </li>
  );
}
