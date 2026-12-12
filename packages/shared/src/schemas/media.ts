import { z } from "zod";

/**
 * Spec 0017 — a company's media library (ADR 0008). The server (services/api) is the authority: the
 * type is read from the stored file's first bytes, never from the name or the browser's type. These
 * shapes carry no storage access information; a link is a short-lived signed URL.
 * Limits and reason codes mirror services/api/app/media_rules.py.
 */

const MB = 1024 * 1024;
const GB = 1024 * MB;

export const MEDIA_LIMITS = {
  imageMaxBytes: 20 * MB,
  videoMaxBytes: 500 * MB,
  workspaceQuotaBytes: 20 * GB,
  nameMax: 120,
  tagsMax: 5,
  tagMax: 30,
  /** the signed upload link */
  uploadLinkMinutes: 10,
  /** the signed download / preview link */
  downloadLinkMinutes: 5,
  /** an upload never completed is removed after this */
  staleUploadHours: 24,
  /** video length, information only (R-7): 0 to 24 hours */
  durationMaxSeconds: 24 * 60 * 60,
} as const;

export const MediaKindSchema = z.enum(["image", "video"]);
export type MediaKind = z.infer<typeof MediaKindSchema>;

/** The accepted types (R-3): the browser's type picks the expected one, the content decides. */
export const MEDIA_TYPES = {
  "image/jpeg": { kind: "image", label: "JPG" },
  "image/png": { kind: "image", label: "PNG" },
  "image/webp": { kind: "image", label: "WebP" },
  "video/mp4": { kind: "video", label: "MP4" },
  "video/quicktime": { kind: "video", label: "MOV" },
} as const satisfies Record<string, { kind: MediaKind; label: string }>;
export type MediaMime = keyof typeof MEDIA_TYPES;
export const MediaMimeSchema = z.enum(["image/jpeg", "image/png", "image/webp", "video/mp4", "video/quicktime"]);

export const MEDIA_KIND_LABELS: Record<MediaKind, string> = { image: "Görsel", video: "Video" };

export const MediaItemSchema = z
  .object({
    id: z.string(),
    name: z.string(),
    kind: MediaKindSchema,
    mime: MediaMimeSchema,
    sizeBytes: z.number().int().min(0),
    tags: z.array(z.string()),
    /** video only, from the browser's metadata (information, R-7) */
    durationSeconds: z.number().min(0).nullable(),
    width: z.number().int().nullable(),
    height: z.number().int().nullable(),
    uploadedBy: z.string(),
    uploadedAt: z.string(),
    /** images only: a 5-minute signed link made for this request */
    previewUrl: z.string().nullable(),
  })
  .strict();
export type MediaItem = z.infer<typeof MediaItemSchema>;

export const MediaUsageSchema = z
  .object({ usedBytes: z.number().int().min(0), limitBytes: z.number().int().min(0) })
  .strict();
export type MediaUsage = z.infer<typeof MediaUsageSchema>;

export const MediaListResponseSchema = z
  .object({ items: z.array(MediaItemSchema), usage: MediaUsageSchema })
  .strict();
export type MediaListResponse = z.infer<typeof MediaListResponseSchema>;

const nameField = z.string().trim().min(1).max(MEDIA_LIMITS.nameMax);
const tagsField = z.array(z.string().trim().min(1).max(MEDIA_LIMITS.tagMax)).max(MEDIA_LIMITS.tagsMax);

/** Start an upload (R-3): the server reserves the declared size and answers with a signed PUT. */
export const MediaUploadInputSchema = z
  .object({
    name: nameField,
    sizeBytes: z.number().int().min(1),
    contentType: MediaMimeSchema,
    durationSeconds: z.number().min(0).max(MEDIA_LIMITS.durationMaxSeconds).optional(),
    width: z.number().int().min(1).max(100_000).optional(),
    height: z.number().int().min(1).max(100_000).optional(),
  })
  .strict();
export type MediaUploadInput = z.infer<typeof MediaUploadInputSchema>;

export const MediaUploadStartSchema = z
  .object({
    item: MediaItemSchema,
    upload: z
      .object({
        url: z.string(),
        /** the headers the signature covers; the browser sends exactly these */
        headers: z.record(z.string(), z.string()),
        expiresAt: z.string(),
      })
      .strict(),
  })
  .strict();
export type MediaUploadStart = z.infer<typeof MediaUploadStartSchema>;

export const MediaItemResponseSchema = z.object({ item: MediaItemSchema }).strict();
export const MediaEditInputSchema = z.object({ name: nameField.optional(), tags: tagsField.optional() }).strict();
export type MediaEditInput = z.infer<typeof MediaEditInputSchema>;

/** Download and view links of one ready file (R-6): five minutes, made for this request. */
export const MediaLinkResponseSchema = z
  .object({ downloadUrl: z.string(), viewUrl: z.string(), expiresAt: z.string() })
  .strict();
export type MediaLinkResponse = z.infer<typeof MediaLinkResponseSchema>;

export const MediaReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "ROLE_FORBIDDEN",
  "VALIDATION_FAILED",
  "MEDIA_NOT_FOUND",
  "MEDIA_TYPE_UNSUPPORTED",
  "MEDIA_TYPE_MISMATCH",
  "MEDIA_TOO_LARGE",
  "MEDIA_QUOTA_FULL",
  "MEDIA_UPLOAD_INCOMPLETE",
  "MEDIA_STORE_UNAVAILABLE",
]);
export type MediaReasonCode = z.infer<typeof MediaReasonCodeSchema>;

/** Sizes as the screens write them: "2,4 MB", "84 MB", "3,2 GB". */
export function formatBytes(bytes: number): string {
  const comma = (n: number) => n.toFixed(1).replace(".", ",");
  if (bytes >= GB) return `${comma(bytes / GB)} GB`;
  if (bytes >= 10 * MB) return `${Math.round(bytes / MB)} MB`;
  if (bytes >= MB / 10) return `${comma(bytes / MB)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** "0:42", "1:05:09" */
export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

export const MEDIA_MESSAGES = {
  unsupported: "Bu dosya türü desteklenmiyor. Görsel (JPG, PNG, WebP) ya da video (MP4, MOV) yükleyin.",
  mismatch: "Dosyanın içeriği uzantısıyla uyuşmuyor.",
  quotaFull: "Şirketin 20 GB alanı doldu; yeni dosya için önce dosya silin.",
  network: "Bağlantı koptu.",
} as const;

/** The screen's check before an upload starts (AC-2); the server checks again and decides. */
export function mediaUploadProblem(
  file: { type: string; size: number },
  remainingBytes: number,
): { code: MediaReasonCode; message: string } | null {
  const known = (MEDIA_TYPES as Record<string, { kind: MediaKind } | undefined>)[file.type];
  if (!known) return { code: "MEDIA_TYPE_UNSUPPORTED", message: MEDIA_MESSAGES.unsupported };
  if (known.kind === "image" && file.size > MEDIA_LIMITS.imageMaxBytes) {
    return { code: "MEDIA_TOO_LARGE", message: `Görsel en fazla 20 MB olabilir (bu dosya ${formatBytes(file.size)}).` };
  }
  if (known.kind === "video" && file.size > MEDIA_LIMITS.videoMaxBytes) {
    return { code: "MEDIA_TOO_LARGE", message: `Video en fazla 500 MB olabilir (bu dosya ${formatBytes(file.size)}).` };
  }
  if (file.size > remainingBytes) return { code: "MEDIA_QUOTA_FULL", message: MEDIA_MESSAGES.quotaFull };
  return null;
}

/** Tags as typed in one field, comma separated; empties dropped, the same tag once (Turkish folding). */
export function tagsFromText(text: string): string[] {
  const out: string[] = [];
  const seen = new Set<string>();
  for (const raw of text.split(",")) {
    const tag = raw.trim();
    if (!tag) continue;
    const key = foldKey(tag);
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(tag);
  }
  return out;
}

/** Name and tag rules of the detail form (AC-3); the same rules on the server. */
export function mediaEditProblems(name: string, tags: string[]): { name?: string; tags?: string } {
  const out: { name?: string; tags?: string } = {};
  const n = name.trim();
  if (!n) out.name = "Dosya adı boş olamaz.";
  else if (n.length > MEDIA_LIMITS.nameMax) out.name = `Dosya adı en fazla 120 karakter olabilir (şu an ${n.length}).`;
  if (tags.length > MEDIA_LIMITS.tagsMax || tags.some((t) => t.length > MEDIA_LIMITS.tagMax)) {
    out.tags = `En fazla 5 etiket olabilir (şu an ${tags.length}). Her etiket en fazla 30 karakter.`;
  }
  return out;
}

/** The search key: İ I ı → i, then lower case (docs/conventions.md, Turkish letters). */
export function foldKey(text: string): string {
  return text.replace(/[İIı]/g, "i").toLowerCase();
}
