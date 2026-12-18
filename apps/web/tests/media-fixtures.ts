// Spec 0017 web tests: media items and a fake media API. Not a test file.
import type { MediaItem, MediaUploadInput, Workspace } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";

const MB = 1024 * 1024;
export const GB = 1024 * MB;

export const wsOf = (role: Workspace["role"], kind: Workspace["kind"] = "local_business"): Workspace => ({
  id: "a",
  name: "Lavanta Kafe",
  kind,
  description: "",
  role,
});

export function item(id: string, name: string, extra: Partial<MediaItem> = {}): MediaItem {
  const video = name.endsWith(".mp4") || name.endsWith(".mov");
  return {
    id,
    name,
    kind: video ? "video" : "image",
    mime: video ? (name.endsWith(".mov") ? "video/quicktime" : "video/mp4") : name.endsWith(".png") ? "image/png" : "image/jpeg",
    sizeBytes: video ? 84 * MB : Math.round(2.4 * MB),
    tags: [],
    durationSeconds: video ? 42 : null,
    width: video ? null : 1920,
    height: video ? null : 1440,
    uploadedBy: "mert@ornek.com",
    uploadedAt: "2026-12-11T07:12:00Z",
    previewUrl: video ? null : `https://store.test/get/${id}?inline=1`,
    ...extra,
  };
}

export const KAHVALTI = item("m1", "kahvalti-tabagi.jpg", { tags: ["menü", "yaz"] });
export const GOZLEME = item("m2", "gozleme-hazirlik.mp4", { tags: ["reels"], uploadedBy: "ayse@ornek.com" });
export const BAHCE = item("m3", "bahce-masalar.webp", { mime: "image/webp", sizeBytes: Math.round(1.1 * MB), tags: ["mekan"] });

/** A file as the browser hands it over; `size` may be set without holding the bytes. */
export function file(name: string, type: string, size?: number): File {
  const f = new window.File([new Uint8Array(8)], name, { type });
  if (size !== undefined) Object.defineProperty(f, "size", { value: size });
  return f;
}

type Put = (url: string, headers: Record<string, string>, f: Blob, onProgress: (p: number) => void) => Promise<"done" | "network" | "refused">;

/** An in-memory media API; each method can be overridden. `log` records the calls. */
export function fakeMedia(start: MediaItem[], overrides: Record<string, unknown> = {}, usedBytes?: number) {
  let items = [...start];
  const log: string[] = [];
  let n = 100;
  const used = () => usedBytes ?? items.reduce((s, i) => s + i.sizeBytes, 0);
  const pending = new Map<string, MediaItem>();
  const api = {
    list: async () => {
      log.push("list");
      return { ok: true as const, data: { items: [...items], usage: { usedBytes: used(), limitBytes: 20 * GB } } };
    },
    start: async (_ws: string, input: MediaUploadInput) => {
      log.push(`start ${input.name} ${input.contentType} ${input.sizeBytes}`);
      const id = `u${n++}`;
      const it = item(id, input.name, {
        mime: input.contentType,
        kind: input.contentType.startsWith("video/") ? "video" : "image",
        sizeBytes: input.sizeBytes,
        durationSeconds: input.durationSeconds ?? null,
        uploadedAt: "2026-12-11T09:00:00Z",
      });
      pending.set(id, it);
      return {
        ok: true as const,
        data: { item: it, upload: { url: `https://store.test/put/${id}`, headers: { "Content-Type": input.contentType }, expiresAt: "x" } },
      };
    },
    put: (async (url, _h, _f, onProgress) => {
      log.push(`put ${url}`);
      onProgress(62);
      onProgress(100);
      return "done";
    }) as Put,
    complete: async (_ws: string, id: string) => {
      log.push(`complete ${id}`);
      const it = pending.get(id)!;
      items = [it, ...items];
      return { ok: true as const, data: { item: it } };
    },
    edit: async (_ws: string, id: string, input: { name?: string; tags?: string[] }) => {
      log.push(`edit ${id} ${JSON.stringify(input)}`);
      items = items.map((i) => (i.id === id ? { ...i, ...input } : i));
      return { ok: true as const, data: { item: items.find((i) => i.id === id)! } };
    },
    links: async (_ws: string, id: string) => {
      log.push(`links ${id}`);
      return {
        ok: true as const,
        data: { downloadUrl: `https://store.test/get/${id}?inline=0`, viewUrl: `https://store.test/get/${id}?inline=1`, expiresAt: "x" },
      };
    },
    remove: async (_ws: string, id: string) => {
      log.push(`remove ${id}`);
      items = items.filter((i) => i.id !== id);
      return { ok: true as const, data: null };
    },
    probe: async (f: File) => (f.type.startsWith("video/") ? { durationSeconds: 12.5 } : { width: 800, height: 600 }),
    ...overrides,
  };
  return { api: api as unknown as import("../src/lib/media-client.ts").MediaApi, log };
}

export { failure };
