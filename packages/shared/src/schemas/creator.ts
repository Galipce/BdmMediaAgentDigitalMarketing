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

/** not_linked: no account · linked: can read · broken: expired, revoked or refused; a manager reconnects (R-4).
 * Spec 0022 (ADR 0014): the same connection is a company's Meta connection (creator or local business): an
 * Instagram account and/or a Facebook page. */
export const InstagramStatusSchema = z.enum(["not_linked", "linked", "broken"]);
export type InstagramStatus = z.infer<typeof InstagramStatusSchema>;

export const InstagramConnectionSchema = z
  .object({
    status: InstagramStatusSchema,
    /** the connected account's username, without "@"; null when not linked or a page-only connection */
    username: z.string().nullable(),
    /** spec 0022: the connected Facebook page's name; null when there is no page (R-9: reconnect to add one) */
    pageName: z.string().nullable(),
    /** a record; kept when the member leaves or their role changes */
    linkedBy: z.string().nullable(),
    linkedAt: z.string().nullable(),
    linkedByActive: z.boolean(),
    /** when the stored access ends; it is never renewed (G-3, ADR 0011); null when not linked or never ending (R-4a) */
    accessExpiresAt: z.string().nullable(),
    /** spec 0022 R-7: read from Meta when a manager opens the screen, never stored; null when not read
     * (not asked, not the manager, not linked). A count is null when it was not given. */
    followers: z.object({ instagram: z.number().int().min(0).nullable(), page: z.number().int().min(0).nullable() }).strict().nullable(),
    /** spec 0022 R-7: Meta could not be read for the counts; the connection itself is unchanged ("—") */
    countsUnavailable: z.boolean(),
  })
  .strict();
export type InstagramConnection = z.infer<typeof InstagramConnectionSchema>;

export const InstagramConnectionResponseSchema = z.object({ connection: InstagramConnectionSchema }).strict();
export const InstagramConnectStartSchema = z.object({ authorizationUrl: z.string().url() }).strict();

/** The result the callback hands back to the panel in `?instagram=` (AC-1; many_accounts: Revision 2, R-3).
 * Spec 0022 R-12 (services/api/app/meta_rules.py RETURN_RESULTS): many_accounts covers more than one page too. */
export const InstagramReturnSchema = z.enum([
  "connected",
  "denied",
  "not_professional",
  "missing_permission",
  "many_accounts",
  "none_selected",
  "account_elsewhere",
  "permission_not_allowed",
  "busy",
  "failed",
]);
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

/* ------------------------------------------------------------------------------------------------
 * Spec 0019 — the collaboration proposal (iş birliği önerisi) of one brand, built from the creator
 * analysis and the brand's fields. Turkish only (G-4); no price, budget or fee (R-5).
 * ---------------------------------------------------------------------------------------------- */

export const PROPOSAL_DAILY_LIMIT = 10; // R-8 (Türkiye günü)
export const PROPOSAL_TIMEOUT_SECONDS = 60; // R-8, G-3
export const PROPOSAL_ANALYSIS_OLD_DAYS = 30; // R-6, C-3
export const PROPOSAL_IDEAS = 3; // R-5
export const PROPOSAL_METRICS_MIN = 2; // R-5
export const PROPOSAL_METRICS_MAX = 4; // R-5
export const PROPOSAL_LIMITS = { fitMax: 800, ideaTitleMax: 80, ideaDetailMax: 300, formatMax: 200, metricMax: 60 } as const;

export const ProposalIdeaSchema = z
  .object({
    title: z.string().min(1).max(PROPOSAL_LIMITS.ideaTitleMax),
    detail: z.string().min(1).max(PROPOSAL_LIMITS.ideaDetailMax),
  })
  .strict();
export type ProposalIdea = z.infer<typeof ProposalIdeaSchema>;

/** The four sections (R-5); there is no price field, by design. */
export const BrandProposalSchema = z
  .object({
    generatedAt: z.string(),
    /** a record of who prepared it */
    generatedBy: z.string().nullable(),
    /** the analysis it was built from (R-6) */
    analysisGeneratedAt: z.string(),
    /** the analysis was refreshed with the same account since; the proposal still stands (G-2) */
    basedOnPreviousAnalysis: z.boolean(),
    /** why the creator fits; carries at least one number from the analysis */
    fit: z.string().min(1).max(PROPOSAL_LIMITS.fitMax),
    ideas: z.array(ProposalIdeaSchema).length(PROPOSAL_IDEAS),
    /** content type and count in the period, e.g. "4 haftada 3 Reels/video + 1 carousel" */
    format: z.string().min(1).max(PROPOSAL_LIMITS.formatMax),
    metrics: z.array(z.string().min(1).max(PROPOSAL_LIMITS.metricMax)).min(PROPOSAL_METRICS_MIN).max(PROPOSAL_METRICS_MAX),
  })
  .strict();
export type BrandProposal = z.infer<typeof BrandProposalSchema>;

export const BrandProposalResponseSchema = z
  .object({
    proposal: BrandProposalSchema.nullable(),
    /** the company's current analysis; null = none, a proposal cannot be prepared (R-4) */
    analysisGeneratedAt: z.string().nullable(),
    /** the current analysis is older than 30 days: a warning, not a block (R-6) */
    analysisOld: z.boolean(),
    /** proposals left today in this company (R-8) */
    remainingToday: z.number().int().min(0).max(PROPOSAL_DAILY_LIMIT),
    /** a proposal for this brand is being prepared */
    running: z.boolean(),
  })
  .strict();
export type BrandProposalResponse = z.infer<typeof BrandProposalResponseSchema>;

/** A row of the "Markalar ve öneriler" list on the Creator x Marka tab. */
export const CreatorBrandRowSchema = z
  .object({
    id: z.string(),
    name: z.string(),
    proposalAt: z.string().nullable(),
    basedOnPreviousAnalysis: z.boolean(),
  })
  .strict();
export type CreatorBrandRow = z.infer<typeof CreatorBrandRowSchema>;
export const CreatorBrandsResponseSchema = z.object({ brands: z.array(CreatorBrandRowSchema) }).strict();
export type CreatorBrandsResponse = z.infer<typeof CreatorBrandsResponseSchema>;

export const ProposalReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "BRAND_NOT_FOUND",
  "ROLE_FORBIDDEN",
  "ANALYSIS_MISSING",
  "PROPOSAL_LIMIT",
  "PROPOSAL_RUNNING",
  "PROPOSAL_DISCARDED",
  "AI_TIMEOUT",
  "AI_UNAVAILABLE",
  "AI_REFUSED",
  "AI_BAD_OUTPUT",
]);
export type ProposalReasonCode = z.infer<typeof ProposalReasonCodeSchema>;

const PROPOSAL_FAILED = "Öneri hazırlanamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin.";

/** R-10: one fixed Turkish message per reason; the AI's raw output is never shown. Every failure of
 * the model (timeout, outage, refusal, bad output) reads the same (design `ProposalStates` 9). */
export const PROPOSAL_REASON_MESSAGES: Record<ProposalReasonCode, string> = {
  WORKSPACE_NOT_FOUND: "Şirket bulunamadı.",
  BRAND_NOT_FOUND: "Marka bulunamadı.",
  ROLE_FORBIDDEN: "Bu işlem için yetkiniz yok.",
  ANALYSIS_MISSING: "Önce creator analizini başlatın. Öneri, creator analizindeki sayılara dayanır.",
  PROPOSAL_LIMIT: "Bugünkü 10 öneri hakkı doldu. Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden hazırlayabilirsiniz.",
  PROPOSAL_RUNNING: "Bu marka için öneri hazırlanıyor. Bitince sayfayı yenileyin.",
  PROPOSAL_DISCARDED: "Öneri hazırlanırken marka ya da Instagram bağlantısı değişti; sonuç kaydedilmedi. Günlük hakkınızdan düşülmedi.",
  AI_TIMEOUT: PROPOSAL_FAILED,
  AI_UNAVAILABLE: PROPOSAL_FAILED,
  AI_REFUSED: PROPOSAL_FAILED,
  AI_BAD_OUTPUT: PROPOSAL_FAILED,
};

// --- Spec 0020: brand discovery per category (ADR 0012) ------------------------------------------

export const DISCOVERY_DAILY_LIMIT = 10; // R-4, C-4 (Türkiye günü)
export const DISCOVERY_TIMEOUT_SECONDS = 90; // R-4
export const DISCOVERY_BRANDS_MAX = 5; // R-2, C-2
export const DISCOVERY_SOURCES_MAX = 3; // R-2, G-7
export const DISCOVERY_LIMITS = { nameMax: 80, whyMax: 300, urlMax: 2048, categoryMax: 40 } as const;

/** the brand's Instagram handle rule (spec 0012), without the leading @ (G-3) */
export const DISCOVERY_INSTAGRAM_RE = /^[A-Za-z0-9._]{1,30}$/;

const httpsUrl = z
  .string()
  .max(DISCOVERY_LIMITS.urlMax)
  .url()
  .refine((u) => u.startsWith("https://"), { message: "https only" });

/** One brand the search found (R-3); `existingBrandId` is set when the panel already has it (R-8, G-6). */
export const DiscoveredBrandSchema = z
  .object({
    name: z.string().min(1).max(DISCOVERY_LIMITS.nameMax),
    instagram: z.string().regex(DISCOVERY_INSTAGRAM_RE).nullable(),
    website: httpsUrl,
    why: z.string().min(1).max(DISCOVERY_LIMITS.whyMax),
    sources: z.array(httpsUrl).min(1).max(DISCOVERY_SOURCES_MAX),
    existingBrandId: z.string().nullable(),
  })
  .strict();
export type DiscoveredBrand = z.infer<typeof DiscoveredBrandSchema>;

/** The last result of one category (R-7): who searched, when, 1–5 brands. */
export const DiscoveryResultSchema = z
  .object({
    generatedAt: z.string(),
    generatedBy: z.string(),
    brands: z.array(DiscoveredBrandSchema).min(1).max(DISCOVERY_BRANDS_MAX),
  })
  .strict();
export type DiscoveryResult = z.infer<typeof DiscoveryResultSchema>;

export const CategoryDiscoverySchema = z
  .object({
    /** the category as the analysis names it */
    category: z.string().min(1).max(DISCOVERY_LIMITS.categoryMax),
    result: DiscoveryResultSchema.nullable(),
    /** a search for this category is running */
    running: z.boolean(),
  })
  .strict();
export type CategoryDiscovery = z.infer<typeof CategoryDiscoverySchema>;

export const DiscoveryResponseSchema = z
  .object({
    /** in the analysis's order; empty when there is no analysis (R-1) */
    categories: z.array(CategoryDiscoverySchema),
    /** searches left today in this company (R-4) */
    remainingToday: z.number().int().min(0).max(DISCOVERY_DAILY_LIMIT),
  })
  .strict();
export type DiscoveryResponse = z.infer<typeof DiscoveryResponseSchema>;

export const DiscoveryRequestSchema = z.object({ category: z.string().min(1).max(DISCOVERY_LIMITS.categoryMax) }).strict();
export type DiscoveryRequest = z.infer<typeof DiscoveryRequestSchema>;

export const DiscoveryReasonCodeSchema = z.enum([
  "WORKSPACE_NOT_FOUND",
  "ROLE_FORBIDDEN",
  "ANALYSIS_MISSING",
  "CATEGORY_NOT_FOUND",
  "DISCOVERY_LIMIT",
  "DISCOVERY_RUNNING",
  "DISCOVERY_DISCARDED",
  "DISCOVERY_NO_RESULTS",
  "AI_TIMEOUT",
  "AI_UNAVAILABLE",
  "AI_REFUSED",
  "AI_BAD_OUTPUT",
]);
export type DiscoveryReasonCode = z.infer<typeof DiscoveryReasonCodeSchema>;

const DISCOVERY_FAILED = "Marka araması yapılamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin.";

/** R-6: one fixed Turkish message per reason; a model or search failure of any kind reads the same
 * (design `CxdDiscoveryStates` 7); the AI's raw output and web content are never shown. */
export const DISCOVERY_REASON_MESSAGES: Record<DiscoveryReasonCode, string> = {
  WORKSPACE_NOT_FOUND: "Şirket bulunamadı.",
  ROLE_FORBIDDEN: "Bu işlem için yetkiniz yok.",
  ANALYSIS_MISSING: "Önce creator analizini başlatın. Kategoriler creator analiziyle gelir.",
  CATEGORY_NOT_FOUND: "Bu kategori güncel creator analizinde yok. Sayfayı yenileyin.",
  DISCOVERY_LIMIT: "Bugünkü 10 arama hakkı doldu. Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden arayabilirsiniz.",
  DISCOVERY_RUNNING: "Bu kategoride marka araması sürüyor. Bitince sayfayı yenileyin.",
  DISCOVERY_DISCARDED: "Arama sürerken creator analizi ya da Instagram bağlantısı değişti; sonuç kaydedilmedi. Günlük hakkınızdan düşülmedi.",
  DISCOVERY_NO_RESULTS: "Bu kategori için kaynağıyla doğrulanan bir marka bulunamadı. Günlük hakkınızdan düşülmedi.",
  AI_TIMEOUT: DISCOVERY_FAILED,
  AI_UNAVAILABLE: DISCOVERY_FAILED,
  AI_REFUSED: DISCOVERY_FAILED,
  AI_BAD_OUTPUT: DISCOVERY_FAILED,
};
