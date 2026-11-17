import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  applyTimelineOp,
  undoTimelineOp,
  redoTimelineOp,
  VoiceCommandSchema,
  type TimelineOp,
  type TimelineState
} from "../src/index.ts";

describe("Shared Editor Undo / Redo & Failure Schema (Spec 0007 / CB-6)", () => {
  const opPool: TimelineOp[] = [
    {
      id: "op-1",
      type: "trim",
      startTimeMs: 0,
      endTimeMs: 3000,
      params: {},
      appliedAt: "2026-11-18T00:00:01.000Z"
    },
    {
      id: "op-2",
      type: "caption",
      startTimeMs: 3000,
      endTimeMs: 7000,
      params: { text: "Yazı 1" },
      appliedAt: "2026-11-18T00:00:02.000Z"
    },
    {
      id: "op-3",
      type: "b_roll",
      startTimeMs: 7000,
      endTimeMs: 12000,
      params: {},
      appliedAt: "2026-11-18T00:00:03.000Z"
    },
    {
      id: "op-4",
      type: "speed",
      startTimeMs: 12000,
      endTimeMs: 18000,
      params: { speedFactor: 2.0 },
      appliedAt: "2026-11-18T00:00:04.000Z"
    },
    {
      id: "op-5",
      type: "caption",
      startTimeMs: 18000,
      endTimeMs: 22000,
      params: { text: "Yazı 2" },
      appliedAt: "2026-11-18T00:00:05.000Z"
    },
    {
      id: "op-6",
      type: "trim",
      startTimeMs: 22000,
      endTimeMs: 25000,
      params: {},
      appliedAt: "2026-11-18T00:00:06.000Z"
    }
  ];

  test("CB-6: Exhaustive {apply, undo, redo} sequences of length <= 6 maintain state invariants", () => {
    // 3^6 = 729 sequence generation
    const actions = ["apply", "undo", "redo"] as const;

    function generateSequences(depth: number): (typeof actions[number])[][] {
      if (depth === 0) return [[]];
      const prev = generateSequences(depth - 1);
      const result: (typeof actions[number])[][] = [];
      for (const seq of prev) {
        for (const act of actions) {
          result.push([...seq, act]);
        }
      }
      return result;
    }

    const allSequences = generateSequences(6);
    assert.equal(allSequences.length, 729);

    for (const seq of allSequences) {
      let state: TimelineState = {
        trackId: "track-1",
        totalDurationMs: 60000,
        operations: [],
        undoStack: [],
        redoStack: []
      };

      let nextOpIndex = 0;

      for (const act of seq) {
        if (act === "apply") {
          const op = opPool[nextOpIndex % opPool.length];
          nextOpIndex++;
          state = applyTimelineOp(state, op);
          assert.equal(state.redoStack.length, 0, "apply must clear redoStack");
        } else if (act === "undo") {
          const prevOps = state.operations;
          state = undoTimelineOp(state);
          if (prevOps.length > 0) {
            const lastUndone = prevOps[prevOps.length - 1];
            assert.equal(
              state.redoStack[state.redoStack.length - 1]?.id,
              lastUndone.id,
              "undone op must be at the end of redoStack"
            );
          }
        } else if (act === "redo") {
          const prevRedo = state.redoStack;
          state = redoTimelineOp(state);
          if (prevRedo.length > 0) {
            const redone = prevRedo[prevRedo.length - 1];
            assert.equal(
              state.operations[state.operations.length - 1]?.id,
              redone.id,
              "redone op must return to operations"
            );
          }
        }

        // Invariant 1: undoStack is always identical to operations
        assert.deepEqual(
          state.undoStack,
          state.operations,
          "undoStack must equal operations at every step"
        );

        // Invariant 2: No duplicate IDs across operations and redoStack
        const opIds = state.operations.map((o) => o.id);
        const redoIds = state.redoStack.map((o) => o.id);
        const allIds = [...opIds, ...redoIds];
        const uniqueIds = new Set(allIds);
        assert.equal(
          allIds.length,
          uniqueIds.size,
          "no operation ID may appear more than once across operations and redoStack"
        );
      }
    }
  });

  test("CB-6: Web initial seeded state (empty undoStack) is cleanly undoable", () => {
    const webInitialState: TimelineState = {
      trackId: "track-main",
      totalDurationMs: 60000,
      operations: [opPool[0], opPool[1]],
      undoStack: [],
      redoStack: []
    };

    // First undo
    const u1 = undoTimelineOp(webInitialState);
    assert.equal(u1.operations.length, 1);
    assert.equal(u1.operations[0].id, opPool[0].id);
    assert.deepEqual(u1.undoStack, u1.operations);
    assert.equal(u1.redoStack.length, 1);
    assert.equal(u1.redoStack[0].id, opPool[1].id);

    // Second undo
    const u2 = undoTimelineOp(u1);
    assert.equal(u2.operations.length, 0);
    assert.deepEqual(u2.undoStack, []);
    assert.equal(u2.redoStack.length, 2);
    assert.equal(u2.redoStack[1].id, opPool[0].id);

    // Redo back
    const r1 = redoTimelineOp(u2);
    assert.equal(r1.operations.length, 1);
    assert.equal(r1.operations[0].id, opPool[0].id);
    assert.deepEqual(r1.undoStack, r1.operations);
    assert.equal(r1.redoStack.length, 1);

    const r2 = redoTimelineOp(r1);
    assert.equal(r2.operations.length, 2);
    assert.deepEqual(r2.undoStack, r2.operations);
    assert.equal(r2.redoStack.length, 0);
  });

  test("CB-2 / R-8: VoiceCommandSchema validates failureCode and failureReason", () => {
    // Valid failed command
    const failedCmd = VoiceCommandSchema.parse({
      id: "cmd-f1",
      rawTranscript: "altyazı ekle ve kes",
      confidenceScore: 0.3,
      status: "failed",
      failureCode: "MULTIPLE_ACTIONS",
      failureReason: "Birden fazla eylem tespit edildi."
    });
    assert.equal(failedCmd.status, "failed");
    assert.equal(failedCmd.failureCode, "MULTIPLE_ACTIONS");
    assert.equal(failedCmd.failureReason, "Birden fazla eylem tespit edildi.");

    // Interpreted command with null failureCode/reason
    const okCmd = VoiceCommandSchema.parse({
      id: "cmd-ok",
      rawTranscript: "ilk 3 saniyeyi kes",
      confidenceScore: 0.95,
      status: "interpreted",
      failureCode: null,
      failureReason: null
    });
    assert.equal(okCmd.status, "interpreted");
    assert.equal(okCmd.failureCode, null);
    assert.equal(okCmd.failureReason, null);

    // Invalid failureCode enum rejected
    assert.throws(() => {
      VoiceCommandSchema.parse({
        id: "cmd-bad",
        rawTranscript: "test",
        confidenceScore: 0.3,
        status: "failed",
        failureCode: "UNKNOWN_CODE",
        failureReason: "test"
      });
    });
  });
});
