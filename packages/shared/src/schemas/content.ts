import { z } from "zod";

/** Spec 0023 / ADR 0015: content — brand voice, drafts, AI preparation, approval and per-channel
 * publications. The same limits as services/api/app/content_rules.py. */

export const CONTENT_KINDS = ["post", "carousel", "reels", "story"] as const;
export const CONTENT_CHANNELS = ["ig", "fb"] as const;
export const CONTENT_NOTE_MAX = 500;
export const CONTENT_TEXT_MAX = 2200;
export const CONTENT_HASHTAGS_MAX = 30;
export const CONTENT_AI_DAILY_LIMIT = 30;
export const CONTENT_AI_TIMEOUT_SECONDS = 60;
export const CONTENT_AI_IMAGES_MAX = 4;
export const CAROUSEL_MIN = 2;
export const CAROUSEL_MAX = 10;
export const BRAND_VOICE_TONE_MAX = 1000;
export const BRAND_VOICE_AVOID_MAX = 500;
export const BRAND_VOICE_EXAMPLES_MAX = 3;

export const ContentKindSchema = z.enum(CONTENT_KINDS);
export type ContentKind = z.infer<typeof ContentKindSchema>;
export const ContentChannelSchema = z.enum(CONTENT_CHANNELS);
export type ContentChannel = z.infer<typeof ContentChannelSchema>;

export const CONTENT_KIND_LABELS: Record<ContentKind, string> = {
  post: "Gönderi",
  carousel: "Carousel",
  reels: "Reels",
  story: "Hikâye",
};
export const CONTENT_KIND_RULES: Record<ContentKind, string> = {
  post: "1 görsel",
  carousel: "2–10 görsel/video",
  reels: "1 video",
  story: "1 görsel ya da video",
};

export const BrandVoiceSchema = z
  .object({
    tone: z.string().max(BRAND_VOICE_TONE_MAX),
    avoid: z.string().max(BRAND_VOICE_AVOID_MAX),
    examples: z.array(z.string().min(1).max(CONTENT_TEXT_MAX)).max(BRAND_VOICE_EXAMPLES_MAX),
    canEdit: z.boolean(),
  })
  .strict();
export type BrandVoice = z.infer<typeof BrandVoiceSchema>;

export const PublicationStateSchema = z.enum(["publishing", "published", "failed", "unknown", "expired"]);
export type PublicationState = z.infer<typeof PublicationStateSchema>;

export const PublicationSchema = z
  .object({
    channel: ContentChannelSchema,
    state: PublicationStateSchema,
    permalink: z.string().url().nullable(),
    reason: z.string().nullable(),
  })
  .strict();
export type Publication = z.infer<typeof PublicationSchema>;

export const ContentItemSchema = z
  .object({
    id: z.string(),
    kind: ContentKindSchema,
    mediaIds: z.array(z.string()).min(1).max(CAROUSEL_MAX),
    note: z.string().max(CONTENT_NOTE_MAX),
    caption: z.string(),
    hashtags: z.array(z.string()),
    channels: z.array(ContentChannelSchema).min(1),
    version: z.number().int().positive(),
    captionEdited: z.boolean(),
    status: z.enum(["draft", "approved"]),
    approvedText: z.string().nullable(),
    approvedByEmail: z.string().nullable(),
    approvedAt: z.string().nullable(),
    createdByEmail: z.string(),
    createdAt: z.string(),
    publications: z.array(PublicationSchema),
    aiRunning: z.boolean(),
    deletable: z.boolean(),
  })
  .strict();
export type ContentItem = z.infer<typeof ContentItemSchema>;

export const ChannelAvailabilitySchema = z
  .object({ available: z.boolean(), reason: z.string().nullable(), label: z.string().nullable() })
  .strict();
export const ContentChannelsSchema = z
  .object({ ig: ChannelAvailabilitySchema, fb: ChannelAvailabilitySchema })
  .strict();
export type ContentChannels = z.infer<typeof ContentChannelsSchema>;

/** Plan M-7: the one string shown at approval, frozen and sent; a story has none. */
export function finalText(kind: ContentKind, caption: string, hashtags: string[]): string {
  if (kind === "story") return "";
  const text = caption.trim();
  const tags = hashtags.join(" ");
  return text && tags ? `${text}\n\n${tags}` : text || tags;
}

export function normalizeHashtags(tags: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of tags) {
    const tag = "#" + raw.trim().replace(/^#+/, "");
    const key = tag.toLocaleLowerCase("tr");
    if (tag !== "#" && !seen.has(key)) {
      seen.add(key);
      out.push(tag);
    }
  }
  return out;
}

/** R-3: post 1 image; carousel 2–10; reels 1 video; story 1 image or video. */
export function kindMediaOk(kind: ContentKind, media: { kind: "image" | "video" }[]): boolean {
  const images = media.filter((m) => m.kind === "image").length;
  const videos = media.length - images;
  switch (kind) {
    case "post":
      return images === 1 && videos === 0;
    case "carousel":
      return media.length >= CAROUSEL_MIN && media.length <= CAROUSEL_MAX;
    case "reels":
      return videos === 1 && images === 0;
    case "story":
      return media.length === 1;
  }
}

/** R-8: the fixed reasons a channel did not publish (services/api content_rules.PUBLICATION_REASON_MESSAGES). */
export const PUBLICATION_REASON_MESSAGES: Record<string, string> = {
  meta_busy: "Meta şu an yanıt vermiyor; yeniden deneyebilirsiniz.",
  limit: "Meta'nın günlük paylaşım sınırına ulaşıldı.",
  no_publish_permission: "Meta bağlantısında paylaşım izni yok; yeniden bağlayın.",
  connection_broken: "Meta bağlantısı koptu; yeniden bağlayın.",
  connection_changed: "Paylaşım sürerken Meta bağlantısı değişti.",
  meta_rejected: "Meta içeriği kabul etmedi (biçim ya da içerik).",
  meta_processing: "Meta medyayı işleyemedi.",
  meta_unavailable: "Meta bağlantısı yapılandırılmamış.",
  page_token_unavailable: "Facebook sayfasının erişim bilgisi alınamadı; yeniden bağlayın.",
  media_missing: "Medyalardan biri silinmiş.",
  expired: "30 dakika içinde paylaşılamadı.",
  no_answer: "Meta zamanında cevap vermedi; kanalda kontrol edin.",
  marked_by_manager: "Yönetici paylaşıldı olarak işaretledi.",
};

export const PUBLICATION_STATE_LABELS: Record<PublicationState, string> = {
  publishing: "Paylaşılıyor…",
  published: "Paylaşıldı",
  failed: "Başarısız",
  unknown: "Sonuç bilinmiyor",
  expired: "Süresi doldu",
};
