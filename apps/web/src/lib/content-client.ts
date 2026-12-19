import type { BrandVoice, ContentChannels, ContentItem } from "@bdm/shared";
import { call, json } from "./brands-client";

/* Spec 0023: the content routes (services/api/app/routes_content.py) and the browser-side picture
   preparation for the AI (plan R-6, N-10): pictures are shrunk to ≤1568 px JPEG here; a video gives
   its frame at one second. The server never downloads media for the AI. */

const ws = (id: string) => `/api/workspaces/${encodeURIComponent(id)}`;
const item = (id: string, itemId: string) => `${ws(id)}/content/${encodeURIComponent(itemId)}`;

export type DraftInput = {
  kind?: ContentItem["kind"];
  mediaIds?: string[];
  channels?: ContentItem["channels"];
  note?: string;
  caption?: string;
  hashtags?: string[];
};

export type ChannelsResponse = { channels: ContentChannels; reasons: Record<string, string> };

export const contentApi = {
  list: (w: string) => call<{ items: ContentItem[] }>(`${ws(w)}/content`),
  get: (w: string, i: string) => call<{ item: ContentItem }>(item(w, i)),
  create: (w: string, input: DraftInput) => call<{ item: ContentItem }>(`${ws(w)}/content`, json("POST", input)),
  update: (w: string, i: string, input: DraftInput) => call<{ item: ContentItem }>(item(w, i), json("PATCH", input)),
  remove: (w: string, i: string) => call<null>(item(w, i), json("DELETE")),
  prepare: (w: string, i: string, images: string[], confirmOverwrite = false) =>
    call<{ item: ContentItem; remainingToday: number }>(`${item(w, i)}/prepare`, json("POST", { images, confirmOverwrite })),
  channels: (w: string) => call<ChannelsResponse>(`${ws(w)}/content-channels`),
  share: (w: string, i: string, expectedVersion: number) =>
    call<{ item: ContentItem }>(`${item(w, i)}/share`, json("POST", { expectedVersion })),
  advance: (w: string, i: string) => call<{ item: ContentItem }>(`${item(w, i)}/advance`, json("POST")),
  retry: (w: string, i: string, channel: string, confirmChecked = false) =>
    call<{ item: ContentItem }>(`${item(w, i)}/publications/${channel}/retry`, json("POST", { confirmChecked })),
  markPublished: (w: string, i: string, channel: string) =>
    call<{ item: ContentItem }>(`${item(w, i)}/publications/${channel}/mark-published`, json("POST")),
  voice: (w: string) => call<{ brandVoice: BrandVoice }>(`${ws(w)}/brand-voice`),
  saveVoice: (w: string, v: Omit<BrandVoice, "canEdit">) => call<{ brandVoice: BrandVoice }>(`${ws(w)}/brand-voice`, json("PUT", v)),
};

export type ContentApi = typeof contentApi;

const AI_SIDE = 1568;
const AI_IMAGE_MAX_BYTES = 1_500_000;

function toJpeg(source: CanvasImageSource, width: number, height: number): string | null {
  const scale = Math.min(1, AI_SIDE / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
  for (const quality of [0.85, 0.7, 0.55]) {
    const data = canvas.toDataURL("image/jpeg", quality).split(",")[1] ?? "";
    if (data && (data.length * 3) / 4 <= AI_IMAGE_MAX_BYTES) return data;
  }
  return null;
}

/** One picture for the AI from a media link: an image shrunk, or a video's frame at one second.
    `crossOrigin="anonymous"`: the store's CORS allows the panel to read it (0017). Null when it fails;
    the AI then works from the note alone. */
export function aiPicture(url: string, kind: "image" | "video"): Promise<string | null> {
  return new Promise((resolve) => {
    const done = (v: string | null) => resolve(v);
    const timer = setTimeout(() => done(null), 15000);
    if (kind === "image") {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => {
        clearTimeout(timer);
        try {
          done(toJpeg(img, img.naturalWidth, img.naturalHeight));
        } catch {
          done(null);
        }
      };
      img.onerror = () => {
        clearTimeout(timer);
        done(null);
      };
      img.src = url;
    } else {
      const video = document.createElement("video");
      video.crossOrigin = "anonymous";
      video.muted = true;
      video.preload = "auto";
      video.onloadedmetadata = () => {
        video.currentTime = Math.min(1, Math.max(0, (video.duration || 1) / 2));
      };
      video.onseeked = () => {
        clearTimeout(timer);
        try {
          done(toJpeg(video, video.videoWidth, video.videoHeight));
        } catch {
          done(null);
        }
      };
      video.onerror = () => {
        clearTimeout(timer);
        done(null);
      };
      video.src = url;
    }
  });
}
