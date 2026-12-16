import { z } from "zod";

/**
 * Spec 0018 — Creator x Marka: the creator's Instagram connection and the AI creator analysis
 * (ADR 0009). The server (services/api) is the authority; no access information, no raw caption and no
 * post id ever appears in these shapes.
 */

export const CREATOR_ANALYSIS_DAILY_LIMIT = 3; // R-6, C-6 (Türkiye günü)
export const CREATOR_ANALYSIS_TIMEOUT_SECONDS = 90; // R-6, G-4
export const CREATOR_POSTS_LIMIT = 50; // R-7
export const CREATOR_INSIGHTS_DAYS = 30; // R-7
export const CREATOR_CAPTION_MAX_FOR_AI = 500; // R-8, G-7
export const CREATOR_AUDIENCE_MIN_FOLLOWERS = 100; // R-7
export const CREATOR_FEW_POSTS_MAX = 4; // R-9, G-6
export const CREATOR_TOP_POSTS = 5; // R-9
export const INSTAGRAM_EXPIRY_WARNING_DAYS = 10; // R-4, G-3

/** not_linked: no account · linked: can read · broken: expired, revoked or refused; a manager reconnects (R-4) */
export const InstagramStatusSchema = z.enum(["not_linked", "linked", "broken"]);
export type InstagramStatus = z.infer<typeof InstagramStatusSchema>;

export const InstagramConnectionSchema = z
  .object({
    status: InstagramStatusSchema,
    /** the connected account's username, without "@"; null when not linked */
    username: z.string().nullable(),
    /** a record; kept when the member leaves or their role changes */
    linkedBy: z.string().nullable(),
    linkedAt: z.string().nullable(),
    linkedByActive: z.boolean(),
    /** when the stored access ends; it is never renewed (G-3, ADR 0011); null when not linked or never ending (R-4a) */
    accessExpiresAt: z.string().nullable(),
  })
  .strict();
export type InstagramConnection = z.infer<typeof InstagramConnectionSchema>;

export const InstagramConnectionResponseSchema = z.object({ connection: InstagramConnectionSchema }).strict();
export const InstagramConnectStartSchema = z.object({ authorizationUrl: z.string().url() }).strict();

/** The result the callback hands back to the panel in `?instagram=` (AC-1; many_accounts: Revision 2, R-3). */
export const InstagramReturnSchema = z.enum(["connected", "denied", "not_professional", "missing_permission", "many_accounts", "failed"]);
export type InstagramReturn = z.infer<typeof InstagramReturnSchema>;

/** G-3: the warning shows when fewer than 10 days are left on a linked connection. */
export function instagramExpiryWarning(connection: InstagramConnection, now: Date): boolean {
  if (connection.status !== "linked" || connection.accessExpiresAt === null) return false;
  const ends = Date.parse(connection.accessExpiresAt);
  if (Number.isNaN(ends)) return false;
  return ends - now.getTime() < INSTAGRAM_EXPIRY_WARNING_DAYS * 24 * 60 * 60 * 1000;
}

/** reels · video (not a reel) · carousel · image — counted by the panel, not the model (R-9) */
export const PostTypeSchema = z.enum(["reels", "video", "carousel", "image"]);
export type PostType = z.infer<typeof PostTypeSchema>;
export const POST_TYPE_LABELS: Record<PostType, string> = {
  reels: "Reels",
  video: "Video",
  carousel: "Karusel",
  image: "Görsel",
};

const count = z.number().int().min(0);

export const FormatStatSchema = z
  .object({ type: PostTypeSchema, posts: count.min(1), avgEngagement: count })
  .strict();

export const AudienceShareSchema = z.object({ label: z.string().min(1).max(80), percent: z.number().min(0).max(100) }).strict();

/** Only aggregate percentages (R-7); null below 100 followers or when Instagram gives none. */
export const AudienceSchema = z
  .object({
    age: z.array(AudienceShareSchema).max(10),
    gender: z.array(AudienceShareSchema).max(5),
    country: z.array(AudienceShareSchema).max(10),
    city: z.array(AudienceShareSchema).max(10),
  })
  .strict();

export const TopPostSchema = z
  .object({
    rank: z.number().int().min(1).max(CREATOR_TOP_POSTS),
    type: PostTypeSchema,
    postedAt: z.string(),
    /** likes + comments (G-5) */
    engagement: count,
    /** the post on Instagram; the only post detail the panel keeps (R-10) */
    permalink: z.string().url(),
    /** written by the model: why it stood out */
    why: z.string().min(1).max(300),
  })
  .strict();

/** The texts the model writes; every count beside them comes from the panel (R-9). */
export const AnalysisTextSchema = z
  .object({
    niche: z.string().min(1).max(800),
    topics: z.array(z.string().min(1).max(40)).min(1).max(6),
    tone: z.string().min(1).max(800),
    /** null when there is no audience section */
    audience: z.string().min(1).max(800).nullable(),
    categories: z.array(z.string().min(1).max(40)).min(1).max(8),
  })
  .strict();
export type AnalysisText = z.infer<typeof AnalysisTextSchema>;

export const CreatorAnalysisSchema = z
  .object({
    generatedAt: z.string(),
    /** a record of who ran it */
    generatedBy: z.string().nullable(),
    periodStart: z.string(),
    periodEnd: z.string(),
    stats: z
      .object({
        followers: count,
        postsAnalyzed: count.min(1),
        reach30d: count.nullable(),
        avgEngagement: count,
        formats: z.array(FormatStatSchema).min(1).max(4),
      })
      .strict(),
    /** R-9, G-6: 1–4 posts */
    fewPosts: z.boolean(),
    /** R-7a (Revision 1): Instagram gave no caption for any post; the model wrote without them */
    captionsMissing: z.boolean(),
    text: AnalysisTextSchema,
    audience: AudienceSchema.nullable(),
    topPosts: z.array(TopPostSchema).min(1).max(CREATOR_TOP_POSTS),
  })
  .strict();
export type CreatorAnalysis = z.infer<typeof CreatorAnalysisSchema>;

export const CreatorAnalysisResponseSchema = z
  .object({
    analysis: CreatorAnalysisSchema.nullable(),
    /** analyses left today in this company (R-6) */
    remainingToday: z.number().int().min(0).max(CREATOR_ANALYSIS_DAILY_LIMIT),
    /** another analysis is running in this company */
    running: z.boolean(),
  })
  .strict();
export type CreatorAnalysisResponse = z.infer<typeof CreatorAnalysisResponseSchema>;

export const CreatorReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "ROLE_FORBIDDEN",
  "INSTAGRAM_UNAVAILABLE",
  "INSTAGRAM_NOT_LINKED",
  "INSTAGRAM_BROKEN",
  "INSTAGRAM_BUSY",
  "INSTAGRAM_NO_POSTS",
  "ANALYSIS_LIMIT",
  "ANALYSIS_RUNNING",
  "ANALYSIS_TIMEOUT",
  "ANALYSIS_DISCARDED",
  "AI_TIMEOUT",
  "AI_UNAVAILABLE",
  "AI_REFUSED",
  "AI_BAD_OUTPUT",
]);
export type CreatorReasonCode = z.infer<typeof CreatorReasonCodeSchema>;

/** R-11: one fixed Turkish message per reason; none of them changes the previous analysis. */
export const CREATOR_REASON_MESSAGES: Record<CreatorReasonCode, string> = {
  WORKSPACE_NOT_FOUND: "Şirket bulunamadı.",
  ROLE_FORBIDDEN: "Bu işlem için yetkiniz yok.",
  INSTAGRAM_UNAVAILABLE: "Instagram bağlantısı şu an kullanılamıyor.",
  INSTAGRAM_NOT_LINKED: "Instagram hesabı bağlı değil.",
  INSTAGRAM_BROKEN: "Instagram bağlantısı koptu. Yeniden bağlayın.",
  INSTAGRAM_BUSY: "Instagram şu an yanıt vermiyor. Birkaç dakika sonra tekrar deneyin.",
  INSTAGRAM_NO_POSTS: "Hesapta hiç gönderi yok. Analiz için en az bir gönderi gerekir.",
  ANALYSIS_LIMIT: "Bugünkü 3 analiz hakkı doldu. Haklar gece 00:00'da (Türkiye saati) yenilenir.",
  ANALYSIS_RUNNING: "Bu şirkette bir analiz zaten hazırlanıyor.",
  ANALYSIS_TIMEOUT: "Analiz 90 saniye içinde tamamlanamadı.",
  ANALYSIS_DISCARDED: "Analiz sürerken Instagram bağlantısı değişti; sonuç kaydedilmedi.",
  AI_TIMEOUT: "AI zamanında yanıt vermedi.",
  AI_UNAVAILABLE: "AI şu an kullanılamıyor.",
  AI_REFUSED: "AI bu analizi hazırlamadı.",
  AI_BAD_OUTPUT: "AI geçerli bir analiz döndürmedi.",
};
