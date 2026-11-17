import { z } from "zod";

export const TimelineOpTypeEnum = z.enum([
  "trim",
  "cut",
  "caption",
  "b_roll",
  "filter",
  "speed"
]);
export type TimelineOpType = z.infer<typeof TimelineOpTypeEnum>;

export const TimelineOpSchema = z
  .object({
    id: z.string().min(1),
    type: TimelineOpTypeEnum,
    startTimeMs: z.number().int().nonnegative(),
    endTimeMs: z.number().int().positive(),
    params: z.record(z.string(), z.any()).default({}),
    appliedAt: z.string().datetime()
  })
  .refine((data) => data.endTimeMs > data.startTimeMs, {
    message: "endTimeMs must be strictly greater than startTimeMs",
    path: ["endTimeMs"]
  });
export type TimelineOp = z.infer<typeof TimelineOpSchema>;

export const VoiceCommandStatusEnum = z.enum(["pending", "interpreted", "failed"]);
export type VoiceCommandStatus = z.infer<typeof VoiceCommandStatusEnum>;

export const VoiceCommandFailureCodeEnum = z.enum([
  "NO_ACTION",
  "MULTIPLE_ACTIONS",
  "INVALID_RANGE",
  "DECIMAL_RANGE",
  "SPEED_OUT_OF_RANGE",
  "SPEED_AMBIGUOUS",
  "MISSING_RANGE"
]);
export type VoiceCommandFailureCode = z.infer<typeof VoiceCommandFailureCodeEnum>;

export const VoiceCommandSchema = z.object({
  id: z.string().min(1),
  rawTranscript: z.string().min(2).max(500),
  interpretedOp: TimelineOpSchema.optional(),
  confidenceScore: z.number().min(0).max(1),
  status: VoiceCommandStatusEnum,
  failureCode: VoiceCommandFailureCodeEnum.nullable().optional(),
  failureReason: z.string().nullable().optional()
});
export type VoiceCommand = z.infer<typeof VoiceCommandSchema>;

export const TimelineStateSchema = z.object({
  trackId: z.string().min(1),
  totalDurationMs: z.number().int().positive(),
  operations: z.array(TimelineOpSchema),
  undoStack: z.array(TimelineOpSchema),
  redoStack: z.array(TimelineOpSchema)
});
export type TimelineState = z.infer<typeof TimelineStateSchema>;

export const ExportJobStatusEnum = z.enum([
  "queued",
  "rendering",
  "completed",
  "failed",
  "timed_out"
]);
export type ExportJobStatus = z.infer<typeof ExportJobStatusEnum>;

/**
 * BR-3: Render işi zaman aşımı max 10 dakika (600.000 ms)
 * BR-4: Süreli presigned URL erişim kısıtı max 1 saat (3.600 saniye)
 */
export const VideoExportJobSchema = z.object({
  jobId: z.string().min(1),
  timelineTrackId: z.string().min(1),
  status: ExportJobStatusEnum,
  timeoutMs: z.number().int().min(1000).max(600000).default(600000),
  outputMediaKey: z.string().optional(),
  presignedUrl: z.string().url().optional(),
  expiresInSeconds: z.number().int().min(1).max(3600).default(3600),
  createdAt: z.string().datetime()
});
export type VideoExportJob = z.infer<typeof VideoExportJobSchema>;

/**
 * BR-2: Yerel Geri Alma / Yineleme (Undo / Redo) Motoru (Spec 0007 / CB-6)
 */
export function applyTimelineOp(state: TimelineState, op: TimelineOp): TimelineState {
  const nextOps = [...state.operations, op];
  return {
    ...state,
    operations: nextOps,
    undoStack: [...nextOps],
    redoStack: [] // Yeni işlem eklendiğinde redo geçmişi sıfırlanır
  };
}

export function undoTimelineOp(state: TimelineState): TimelineState {
  if (state.operations.length === 0) {
    return state;
  }
  const lastOp = state.operations[state.operations.length - 1];
  const nextOps = state.operations.slice(0, -1);
  return {
    ...state,
    operations: nextOps,
    undoStack: [...nextOps],
    redoStack: [...state.redoStack, lastOp]
  };
}

export function redoTimelineOp(state: TimelineState): TimelineState {
  if (state.redoStack.length === 0) {
    return state;
  }
  const opToRestore = state.redoStack[state.redoStack.length - 1];
  const nextOps = [...state.operations, opToRestore];
  return {
    ...state,
    operations: nextOps,
    undoStack: [...nextOps],
    redoStack: state.redoStack.slice(0, -1)
  };
}

/**
 * İş Kuralları (BR-3 & BR-4) Doğrulayıcıları
 */
export function validateExportJobTimeout(timeoutMs: number): boolean {
  return timeoutMs > 0 && timeoutMs <= 600000;
}

export function validatePresignedUrlExpiry(expiresInSeconds: number): boolean {
  return expiresInSeconds > 0 && expiresInSeconds <= 3600;
}
