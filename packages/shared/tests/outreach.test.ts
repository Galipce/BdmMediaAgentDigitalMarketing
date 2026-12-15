import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  DraftApproveInputSchema,
  DraftEditInputSchema,
  DraftGenerateInputSchema,
  DraftListResponseSchema,
  DraftSchema,
  OUTREACH_LIMITS,
  OutreachReasonCodeSchema,
  draftTextProblems,
} from "../src/schemas/outreach.ts";

const gen = (b: unknown) => DraftGenerateInputSchema.safeParse(b).success;

describe("Spec 0013 outreach schemas (AC-4)", () => {
  test("generate: channel required, language tr/en, instruction 500 accepted and 501 rejected", () => {
    assert.equal(gen({ channel: "email" }), true);
    assert.equal(gen({ channel: "dm", language: "en" }), true);
    assert.equal(gen({}), false);
    assert.equal(gen({ channel: "sms" }), false);
    assert.equal(gen({ channel: "email", language: "de" }), false);
    assert.equal(gen({ channel: "email", instruction: "a".repeat(500) }), true);
    assert.equal(gen({ channel: "email", instruction: "a".repeat(501) }), false);
    // trimmed before counting
    assert.equal(gen({ channel: "email", instruction: ` ${"a".repeat(500)} ` }), true);
  });

  test("null fields and unknown fields are rejected", () => {
    assert.equal(gen({ channel: "email", language: null }), false);
    assert.equal(gen({ channel: "email", instruction: null }), false);
    assert.equal(gen({ channel: "email", stage: "agreed" }), false);
    assert.equal(DraftEditInputSchema.safeParse({ body: null }).success, false);
    assert.equal(DraftEditInputSchema.safeParse({ status: "approved" }).success, false);
    assert.equal(DraftApproveInputSchema.safeParse({}).success, false);
    assert.equal(DraftApproveInputSchema.safeParse({ expectedVersion: 0 }).success, false);
    assert.equal(DraftApproveInputSchema.safeParse({ expectedVersion: 3 }).success, true);
  });

  test("e-mail text: subject 1/150 accepted, empty/151 rejected; body 5000 accepted, 5001 rejected", () => {
    assert.deepEqual(draftTextProblems("email", "K", "M"), {});
    assert.deepEqual(draftTextProblems("email", "k".repeat(150), "m".repeat(5000)), {});
    assert.ok(draftTextProblems("email", "  ", "M").subject);
    assert.ok(draftTextProblems("email", "k".repeat(151), "M").subject);
    assert.ok(draftTextProblems("email", "K", "").body);
    assert.ok(draftTextProblems("email", "K", "m".repeat(5001)).body);
  });

  test("DM text: 1000 accepted, 1001 and empty rejected; a DM has no subject", () => {
    assert.deepEqual(draftTextProblems("dm", "", "m".repeat(1000)), {});
    assert.ok(draftTextProblems("dm", "", "m".repeat(1001)).body);
    assert.ok(draftTextProblems("dm", "", " ").body);
    assert.ok(draftTextProblems("dm", "Konu", "M").subject);
  });

  test("the daily limit and the reason codes are fixed (AC-8, AC-9)", () => {
    assert.equal(OUTREACH_LIMITS.dailyDrafts, 30);
    for (const code of ["DAILY_LIMIT_REACHED", "AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT", "DRAFT_CHANGED", "DRAFT_APPROVED"]) {
      assert.equal(OutreachReasonCodeSchema.safeParse(code).success, true, code);
    }
  });
});

describe("Spec 0019 proposal-based drafts (AC-8)", () => {
  test("useProposal is an optional boolean; null and text are rejected", () => {
    assert.equal(gen({ channel: "email", useProposal: true }), true);
    assert.equal(gen({ channel: "dm", useProposal: false }), true);
    assert.equal(gen({ channel: "email", useProposal: null }), false);
    assert.equal(gen({ channel: "email", useProposal: "true" }), false);
  });

  test("a draft from before 0019 reads with no proposal; the list says whether the brand has one", () => {
    const draft = DraftSchema.parse({
      id: "d1",
      brandId: "b1",
      channel: "email",
      language: "tr",
      instruction: "",
      subject: "K",
      body: "M",
      status: "draft",
      version: 1,
      createdBy: "ayse@ornek.com",
      createdAt: "2026-12-16T11:12:00Z",
      updatedAt: "2026-12-16T11:12:00Z",
      approvedBy: null,
      approvedAt: null,
    });
    assert.equal(draft.basedOnProposalAt, null);
    const quota = { used: 0, limit: 30, remaining: 30, resetsAt: "2026-12-16T21:00:00Z" };
    const list = DraftListResponseSchema.parse({ drafts: [], quota, companyDescriptionEmpty: false });
    assert.equal(list.proposalAt, null);
  });
});
