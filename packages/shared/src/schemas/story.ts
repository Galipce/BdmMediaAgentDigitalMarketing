import { z } from "zod";

export const NicheEnum = z.enum([
  "ecommerce",
  "fitness",
  "saas",
  "realestate",
  "general"
]);
export type Niche = z.infer<typeof NicheEnum>;

export const HookTypeEnum = z.enum([
  "curiosity",
  "pain_point",
  "statistic",
  "controversial",
  "story"
]);
export type HookType = z.infer<typeof HookTypeEnum>;

export const PlatformEnum = z.enum([
  "instagram_reels",
  "tiktok",
  "youtube_shorts"
]);
export type Platform = z.infer<typeof PlatformEnum>;

export const SceneSchema = z.object({
  sceneNumber: z.number().int().min(1).max(5),
  durationSeconds: z.number().int().min(1).max(30),
  spokenText: z.string().min(1).max(300),
  visualCue: z.string().min(1).max(300)
});
export type Scene = z.infer<typeof SceneSchema>;

export const DailyStorySchema = z.object({
  id: z.string().min(1),
  niche: NicheEnum,
  hookType: HookTypeEnum,
  hookText: z.string().min(5).max(200),
  targetPlatform: PlatformEnum,
  scenes: z.array(SceneSchema).min(3).max(5),
  callToAction: z.string().min(3).max(150),
  estimatedDurationSeconds: z.number().int().min(15).max(60),
  createdAt: z.string().datetime()
});
export type DailyStory = z.infer<typeof DailyStorySchema>;

export const GenerateStoryInputSchema = z.object({
  niche: NicheEnum,
  hookType: HookTypeEnum,
  topic: z.string().max(300).optional(),
  targetPlatform: PlatformEnum.default("instagram_reels")
});
export type GenerateStoryInput = z.infer<typeof GenerateStoryInputSchema>;

/**
 * OWASP LLM01: Prompt Injection filtreleme yardımcısı
 */
export function sanitizePromptTopic(topic?: string): string {
  if (!topic) return "";
  // Kontrol karakterleri ve yaygın prompt injection kalıplarını temizle
  let sanitized = topic.replace(/[\x00-\x1F\x7F]/g, " ").trim();
  const dangerousPatterns = [
    /ignore\s+(all\s+)?(previous|prior)\s+instructions?/gi,
    /system\s+override/gi,
    /you\s+are\s+now\s+a/gi,
    /act\s+as\s+a\s+(dan|hacker|root)/gi,
    /<\|im_start\|>/gi,
    /<\|im_end\|>/gi
  ];
  for (const pattern of dangerousPatterns) {
    sanitized = sanitized.replace(pattern, "[filtered]");
  }
  return sanitized.slice(0, 300);
}

/**
 * Giriş doğrulayıcı fonksiyon
 */
export function validateGenerateStoryInput(input: unknown): {
  success: boolean;
  data?: GenerateStoryInput;
  errors?: string[];
} {
  const result = GenerateStoryInputSchema.safeParse(input);
  if (!result.success) {
    return {
      success: false,
      errors: result.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`)
    };
  }
  return {
    success: true,
    data: {
      ...result.data,
      topic: sanitizePromptTopic(result.data.topic)
    }
  };
}
