import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  TimelineOpSchema,
  VoiceCommandSchema,
  TimelineStateSchema,
  VideoExportJobSchema,
  applyTimelineOp,
  undoTimelineOp,
  redoTimelineOp,
  validateExportJobTimeout,
  validatePresignedUrlExpiry,
  type TimelineOp,
  type TimelineState
} from "../src/index.ts";

describe("Shared Editor — Schemas, State Machine (BR-2) & Business Invariants (BR-3, BR-4)", () => {
  const sampleOp: TimelineOp = {
    id: "op-001",
    type: "trim",
    startTimeMs: 0,
    endTimeMs: 3000,
    params: { action: "silence_removal" },
    appliedAt: "2026-11-17T12:00:00.000Z"
  };

  test("AC-1: TimelineOpSchema and VoiceCommandSchema validate valid data and reject invalid intervals", () => {
    // 1. Geçerli TimelineOp doğrulanır
    const validOp = TimelineOpSchema.parse(sampleOp);
    assert.equal(validOp.id, "op-001");
    assert.equal(validOp.type, "trim");

    // 2. endTimeMs <= startTimeMs reddedilir
    assert.throws(
      () =>
        TimelineOpSchema.parse({
          ...sampleOp,
          startTimeMs: 4000,
          endTimeMs: 2000
        }),
      /endTimeMs must be strictly greater than startTimeMs/
    );

    // 3. Negatif zaman reddedilir
    assert.throws(
      () =>
        TimelineOpSchema.parse({
          ...sampleOp,
          startTimeMs: -100
        }),
      /(too_small|>=0)/i
    );

    // 4. VoiceCommand doğrulanır
    const validVoice = VoiceCommandSchema.parse({
      id: "cmd-001",
      rawTranscript: "ilk 3 saniyedeki sessizliği at",
      interpretedOp: sampleOp,
      confidenceScore: 0.95,
      status: "interpreted"
    });
    assert.equal(validVoice.status, "interpreted");
    assert.equal(validVoice.confidenceScore, 0.95);
  });

  test("AC-2: Client-side local Undo / Redo engine (BR-2)", () => {
    const initialState: TimelineState = {
      trackId: "track-main",
      totalDurationMs: 30000,
      operations: [],
      undoStack: [],
      redoStack: []
    };

    // 1. İlk işlem uygulanır
    const state1 = applyTimelineOp(initialState, sampleOp);
    assert.equal(state1.operations.length, 1);
    assert.equal(state1.operations[0].id, "op-001");
    assert.equal(state1.redoStack.length, 0);

    // 2. İkinci işlem uygulanır (caption)
    const captionOp: TimelineOp = {
      id: "op-002",
      type: "caption",
      startTimeMs: 3000,
      endTimeMs: 8000,
      params: { text: "Büyük Fırsat" },
      appliedAt: "2026-11-17T12:01:00.000Z"
    };
    const state2 = applyTimelineOp(state1, captionOp);
    assert.equal(state2.operations.length, 2);

    // 3. Geri al (Undo)
    const stateUndo1 = undoTimelineOp(state2);
    assert.equal(stateUndo1.operations.length, 1);
    assert.equal(stateUndo1.operations[0].id, "op-001");
    assert.equal(stateUndo1.redoStack.length, 1);
    assert.equal(stateUndo1.redoStack[0].id, "op-002");

    // 4. Yinele (Redo)
    const stateRedo1 = redoTimelineOp(stateUndo1);
    assert.equal(stateRedo1.operations.length, 2);
    assert.equal(stateRedo1.operations[1].id, "op-002");
    assert.equal(stateRedo1.redoStack.length, 0);

    // 5. Boşken geri al güvenlidir
    const emptyUndo = undoTimelineOp(initialState);
    assert.equal(emptyUndo.operations.length, 0);
  });

  test("AC-3: Video render timeout (BR-3) and presigned URL expiry (BR-4) invariants", () => {
    // 1. Geçerli render işi
    const validJob = VideoExportJobSchema.parse({
      jobId: "job-001",
      timelineTrackId: "track-main",
      status: "queued",
      timeoutMs: 600000, // 10 dakika
      expiresInSeconds: 3600, // 1 saat
      createdAt: "2026-11-17T12:00:00.000Z"
    });
    assert.equal(validJob.timeoutMs, 600000);
    assert.equal(validJob.expiresInSeconds, 3600);

    // 2. BR-3: 10 dakikadan (600.000 ms) uzun render zaman aşımı reddedilir
    assert.throws(
      () =>
        VideoExportJobSchema.parse({
          jobId: "job-bad",
          timelineTrackId: "track-main",
          status: "queued",
          timeoutMs: 650000,
          createdAt: "2026-11-17T12:00:00.000Z"
        }),
      /(too_big|<=600000)/i
    );
    assert.equal(validateExportJobTimeout(650000), false);
    assert.equal(validateExportJobTimeout(600000), true);

    // 3. BR-4: 1 saatten (3600 sn) uzun presigned URL süresi reddedilir
    assert.throws(
      () =>
        VideoExportJobSchema.parse({
          jobId: "job-bad-url",
          timelineTrackId: "track-main",
          status: "queued",
          expiresInSeconds: 7200,
          createdAt: "2026-11-17T12:00:00.000Z"
        }),
      /(too_big|<=3600)/i
    );
    assert.equal(validatePresignedUrlExpiry(7200), false);
    assert.equal(validatePresignedUrlExpiry(3600), true);
  });
});
