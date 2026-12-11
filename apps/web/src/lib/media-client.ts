/**
 * Media client (spec 0017), the brands-client shape: never throws on HTTP errors. The file itself goes
 * from the browser straight to the store with the signed PUT the API hands out (ADR 0008); only the
 * headers the signature covers are sent. `probe` reads an image's size or a video's length in the
 * browser (information only, R-7).
 */
import {
  MEDIA_TYPES,
  type MediaEditInput,
  type MediaItem,
  type MediaLinkResponse,
  type MediaListResponse,
  type MediaUploadInput,
  type MediaUploadStart,
} from "@bdm/shared";
import { call, json } from "./brands-client";

const base = (ws: string) => `/api/workspaces/${encodeURIComponent(ws)}/media`;
const one = (ws: string, id: string) => `${base(ws)}/${encodeURIComponent(id)}`;

export type PutResult = "done" | "network" | "refused";
export type FileFacts = { durationSeconds?: number; width?: number; height?: number };

/** The signed PUT with progress (0–100). XMLHttpRequest, since fetch has no upload progress. */
export function putFile(
  url: string,
  headers: Record<string, string>,
  file: Blob,
  onProgress: (percent: number) => void,
): Promise<PutResult> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    for (const [k, v] of Object.entries(headers)) xhr.setRequestHeader(k, v);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && e.total > 0) onProgress(Math.min(100, Math.round((e.loaded / e.total) * 100)));
    };
    xhr.onload = () => resolve(xhr.status >= 200 && xhr.status < 300 ? "done" : "refused");
    xhr.onerror = () => resolve("network");
    xhr.onabort = () => resolve("network");
    xhr.send(file);
  });
}

/** An image's pixel size or a video's length, read by the browser; nothing on failure or after 10 s. */
export function probeFile(file: File): Promise<FileFacts> {
  return new Promise((resolve) => {
    if (typeof URL === "undefined" || typeof URL.createObjectURL !== "function") return resolve({});
    const src = URL.createObjectURL(file);
    let settled = false;
    const done = (facts: FileFacts) => {
      if (settled) return;
      settled = true;
      URL.revokeObjectURL(src);
      resolve(facts);
    };
    setTimeout(() => done({}), 10_000);
    if (file.type.startsWith("image/")) {
      const img = new Image();
      img.onload = () => done(img.naturalWidth > 0 ? { width: img.naturalWidth, height: img.naturalHeight } : {});
      img.onerror = () => done({});
      img.src = src;
    } else {
      const video = document.createElement("video");
      video.preload = "metadata";
      video.onloadedmetadata = () => {
        const d = video.duration;
        const facts: FileFacts = Number.isFinite(d) && d >= 0 && d <= 86400 ? { durationSeconds: Math.round(d * 10) / 10 } : {};
        if (video.videoWidth > 0) Object.assign(facts, { width: video.videoWidth, height: video.videoHeight });
        done(facts);
      };
      video.onerror = () => done({});
      video.src = src;
    }
  });
}

export const mediaApi = {
  list: (ws: string) => call<MediaListResponse>(base(ws)),
  start: (ws: string, input: MediaUploadInput) => call<MediaUploadStart>(`${base(ws)}/uploads`, json("POST", input)),
  complete: (ws: string, id: string) => call<{ item: MediaItem }>(`${one(ws, id)}/complete`, json("POST")),
  edit: (ws: string, id: string, input: MediaEditInput) => call<{ item: MediaItem }>(one(ws, id), json("PATCH", input)),
  links: (ws: string, id: string) => call<MediaLinkResponse>(`${one(ws, id)}/download`),
  remove: (ws: string, id: string) => call<null>(one(ws, id), json("DELETE")),
  put: putFile,
  probe: probeFile,
};

export type MediaApi = typeof mediaApi;

/** "JPG", "MOV" */
export const typeLabel = (item: MediaItem) => MEDIA_TYPES[item.mime].label;
