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

// Spec 0017: reply drafts (ADR 0007)
import { ReplyDraftInputSchema, ReplyDraftResponseSchema, replyDraftBlocker } from "../src/schemas/outreach.ts";
import { GmailConnectionSchema } from "../src/schemas/gmail.ts";

describe("Spec 0017 reply draft schemas (AC-7, AC-11, AC-13)", () => {
  test("input: language tr/en, instruction 500; no channel, no null", () => {
    const ok = (b: unknown) => ReplyDraftInputSchema.safeParse(b).success;
    assert.equal(ok({}), true);
    assert.equal(ok({ language: "en", instruction: "a".repeat(500) }), true);
    assert.equal(ok({ instruction: "a".repeat(501) }), false);
    assert.equal(ok({ language: "de" }), false);
    assert.equal(ok({ channel: "dm" }), false);
    assert.equal(ok({ language: null }), false);
  });

  test("a draft carries replyOf (null for a first-contact one); the response says when the text was cut", () => {
    const base = {
      id: "d", brandId: "b", channel: "email", language: "tr", instruction: "", subject: "Re: K", body: "M",
      status: "draft", version: 1, createdBy: "a@o.com", createdAt: "x", updatedAt: "x", approvedBy: null, approvedAt: null,
    };
    assert.equal(DraftSchema.parse(base).replyOf, null);
    const reply = DraftSchema.parse({ ...base, replyOf: { draftId: "s", at: "2026-12-11T10:05:00Z", from: "pr@x.com" } });
    assert.deepEqual(reply.replyOf, { draftId: "s", at: "2026-12-11T10:05:00Z", from: "pr@x.com" });
    const resp = { draft: base, quota: { used: 1, limit: 30, remaining: 29, resetsAt: "x" } };
    assert.equal(ReplyDraftResponseSchema.safeParse(resp).success, false);
    assert.equal(ReplyDraftResponseSchema.parse({ ...resp, truncated: true }).truncated, true);
    for (const code of ["REPLY_NOT_FOUND", "REPLY_ONLY_AUTO", "REPLY_EMPTY", "REPLY_READ_FAILED", "GMAIL_READ_NOT_GRANTED"]) {
      assert.equal(OutreachReasonCodeSchema.safeParse(code).success, true, code);
    }
  });

  test("the connection says whether the text may be read; an older answer reads as not granted", () => {
    const conn = {
      status: "linked", address: "a@gmail.com", senderName: "x", linkedBy: "a", linkedAt: "x", linkedByActive: true,
      readGranted: true, repliesCheckedAt: null,
    };
    assert.equal(GmailConnectionSchema.parse(conn).textReadGranted, false);
    assert.equal(GmailConnectionSchema.parse({ ...conn, textReadGranted: true }).textReadGranted, true);
  });

  test("when the control shows: writers, a sent e-mail with a real reply, a connection that reads text", () => {
    const reply = { tracking: "tracked", count: 1, lastFrom: "pr@x.com", lastAt: "x", auto: false, bounced: false, gmailUrl: null } as const;
    const draft = { channel: "email", sendState: "sent", reply } as const;
    const gmail = { status: "linked", textReadGranted: true } as const;
    assert.equal(replyDraftBlocker({ draft, canWrite: true, gmail }), null);
    assert.equal(replyDraftBlocker({ draft, canWrite: false, gmail }), "role");
    assert.equal(replyDraftBlocker({ draft: { ...draft, reply: { ...reply, count: 0 } }, canWrite: true, gmail }), "no_reply");
    assert.equal(replyDraftBlocker({ draft: { ...draft, reply: { ...reply, tracking: "untracked" } }, canWrite: true, gmail }), "no_reply");
    assert.equal(replyDraftBlocker({ draft: { ...draft, reply: { ...reply, auto: true } }, canWrite: true, gmail }), "only_auto");
    assert.equal(replyDraftBlocker({ draft: { ...draft, sendState: "unknown" }, canWrite: true, gmail }), "no_reply");
    assert.equal(replyDraftBlocker({ draft, canWrite: true, gmail: { status: "linked", textReadGranted: false } }), "no_read");
    assert.equal(replyDraftBlocker({ draft, canWrite: true, gmail: { status: "broken", textReadGranted: true } }), "broken");
    assert.equal(replyDraftBlocker({ draft, canWrite: true, gmail: null }), "not_linked");
  });
});

import { defaultChoices } from "../src/schemas/contacts.ts";

describe("Spec 0017 R-11: the replier is the default To when a contact", () => {
  test("replier among the contacts: To; otherwise the primary as in 0015", () => {
    const people = [
      { id: "c1", email: "is@lavanta.com", name: "", primary: true },
      { id: "c2", email: "PR@Lavanta-Ornek.com", name: "", primary: false },
    ];
    assert.deepEqual(defaultChoices(people, " pr@lavanta-ornek.com "), { c1: "none", c2: "to" });
    assert.deepEqual(defaultChoices(people, "yabanci@ornek.com"), { c1: "to", c2: "none" });
    assert.deepEqual(defaultChoices(people, null), { c1: "to", c2: "none" });
    assert.deepEqual(defaultChoices(people), { c1: "to", c2: "none" });
  });
});
