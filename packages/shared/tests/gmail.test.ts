import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  DraftSendInputSchema,
  GmailConnectionSchema,
  GmailReasonCodeSchema,
  GmailRemoveResponseSchema,
  DraftReplySchema,
  REPLY_CHECK_TIMEOUT_SECONDS,
  REPLY_WINDOW_DAYS,
  RepliesCheckResponseSchema,
  ReplyTrackingSchema,
  replyStageSuggestion,
  sendBlocker,
} from "../src/schemas/gmail.ts";
import { DraftSchema } from "../src/schemas/outreach.ts";
import { BrandSummarySchema } from "../src/schemas/brands.ts";

const LINKED = {
  status: "linked",
  address: "ornek@gmail.com",
  senderName: "thedidivibe",
  linkedBy: "sahip@ornek.com",
  linkedAt: "2026-12-10T11:05:00Z",
  linkedByActive: true,
};

describe("Spec 0014 Gmail schemas", () => {
  test("connection: the three states; no access field is accepted (AC-10)", () => {
    assert.equal(GmailConnectionSchema.safeParse(LINKED).success, true);
    assert.equal(GmailConnectionSchema.safeParse({ ...LINKED, status: "broken" }).success, true);
    assert.equal(
      GmailConnectionSchema.safeParse({ ...LINKED, status: "not_linked", address: null, linkedBy: null, linkedAt: null }).success,
      true,
    );
    assert.equal(GmailConnectionSchema.safeParse({ ...LINKED, status: "expired" }).success, false);
    assert.equal(GmailConnectionSchema.safeParse({ ...LINKED, refreshToken: "x" }).success, false);
    assert.equal(GmailConnectionSchema.safeParse({ ...LINKED, accessToken: "x" }).success, false);
    assert.equal(GmailRemoveResponseSchema.safeParse({ connection: LINKED, revokeFailed: true }).success, true);
  });

  // spec 0015 supersedes 0014/AC-4 (one recipient, no CC): a send names its To and CC lists (C-7);
  // a forced resend names none (G-4); BCC and attachments stay out (CB-4)
  test("send input: To and CC lists, or force alone", () => {
    assert.equal(DraftSendInputSchema.safeParse({ to: ["a@b.co"], cc: [] }).success, true);
    assert.equal(DraftSendInputSchema.safeParse({ to: ["a@b.co"], cc: ["c@d.co"] }).success, true);
    assert.equal(DraftSendInputSchema.safeParse({ force: true }).success, true);
    assert.equal(DraftSendInputSchema.safeParse({}).success, false);
    assert.equal(DraftSendInputSchema.safeParse({ to: ["a@b.co"] }).success, false);
    assert.equal(DraftSendInputSchema.safeParse({ to: "x@y.com", cc: [] }).success, false);
    // plan A-1: a forced resend may name the recipients chosen again after "Alıcılar değişti"
    assert.equal(DraftSendInputSchema.safeParse({ force: true, to: ["a@b.co"], cc: [] }).success, true);
    assert.equal(DraftSendInputSchema.safeParse({ force: true, to: ["a@b.co"] }).success, false);
    assert.equal(DraftSendInputSchema.safeParse({ to: ["a@b.co"], cc: [], bcc: ["x@y.co"] }).success, false);
    assert.equal(DraftSendInputSchema.safeParse({ to: ["a@b.co"], cc: [], attachments: [] }).success, false);
    assert.equal(DraftSendInputSchema.safeParse({ force: "yes" }).success, false);
  });

  test("a 0013-shaped draft still reads, with an empty send record", () => {
    const d = DraftSchema.parse({
      id: "d1", brandId: "b1", channel: "email", language: "tr", instruction: "", subject: "K", body: "M",
      status: "approved", version: 1, createdBy: "a", createdAt: "t", updatedAt: "t", approvedBy: "b", approvedAt: "t",
    });
    assert.equal(d.sendState, null);
    assert.equal(d.sentBy, null);
    assert.equal(d.sentManually, false);
    assert.deepEqual([d.sentTo, d.sentCc], [[], []]);
  });

  test("reason codes are fixed", () => {
    for (const c of ["GMAIL_NOT_LINKED", "GMAIL_BROKEN", "GMAIL_SEND_UNKNOWN", "DRAFT_ALREADY_SENT", "BRAND_NO_CONTACTS", "RECIPIENTS_CHANGED"]) {
      assert.equal(GmailReasonCodeSchema.safeParse(c).success, true);
    }
    assert.equal(GmailReasonCodeSchema.safeParse("SOMETHING").success, false);
  });

  test("send blocker: every blocked case of AC-5, AC-6, AC-7a; null only when it can go", () => {
    const ok = { channel: "email", status: "approved", sendState: null, contactCount: 1, gmail: "linked", manager: true } as const;
    assert.equal(sendBlocker(ok), null);
    assert.equal(sendBlocker({ ...ok, channel: "dm" }), "dm");
    assert.equal(sendBlocker({ ...ok, status: "draft" }), "unapproved");
    assert.equal(sendBlocker({ ...ok, sendState: "sent" }), "sent");
    assert.equal(sendBlocker({ ...ok, sendState: "unknown" }), "unknown");
    assert.equal(sendBlocker({ ...ok, sendState: "sending" }), "sending");
    assert.equal(sendBlocker({ ...ok, manager: false }), "role");
    // spec 0015 supersedes 0014/AC-5 "no e-mail": a brand with no contact has no send control (CB-5)
    assert.equal(sendBlocker({ ...ok, contactCount: 0 }), "no_contacts");
    assert.equal(sendBlocker({ ...ok, gmail: "not_linked" }), "not_linked");
    assert.equal(sendBlocker({ ...ok, gmail: "broken" }), "broken");
  });
});

describe("Spec 0016 replies (ADR 0006)", () => {
  const REPLY = {
    tracking: "tracked",
    count: 2,
    lastFrom: "pr@lavanta-ornek.com",
    lastAt: "2026-12-11T10:05:00Z",
    auto: false,
    bounced: false,
    gmailUrl: "https://mail.google.com/mail/?authuser=ornek%40gmail.com#all/18c",
  } as const;

  test("connection: readGranted and repliesCheckedAt default for a 0014-shaped answer (AC-6)", () => {
    const c = GmailConnectionSchema.parse(LINKED);
    assert.equal(c.readGranted, false);
    assert.equal(c.repliesCheckedAt, null);
    assert.equal(GmailConnectionSchema.parse({ ...LINKED, readGranted: true, repliesCheckedAt: "t" }).readGranted, true);
  });

  test("reply shape keeps only count, address, time and two flags; never text or a name (AC-3)", () => {
    assert.equal(DraftReplySchema.safeParse(REPLY).success, true);
    assert.equal(DraftReplySchema.safeParse({ ...REPLY, body: "merhaba" }).success, false);
    assert.equal(DraftReplySchema.safeParse({ ...REPLY, fromName: "Ayşe" }).success, false);
    assert.equal(DraftReplySchema.safeParse({ ...REPLY, subject: "Re: x" }).success, false);
    for (const t of ["untracked", "expired", "other_account", "tracked"]) {
      assert.equal(ReplyTrackingSchema.safeParse(t).success, true);
    }
    assert.equal(ReplyTrackingSchema.safeParse("unknown").success, false);
  });

  test("a draft without reply data reads as null; a 0015 brand row has no reply", () => {
    const d = DraftSchema.parse({
      id: "d", brandId: "b", channel: "email", language: "tr", instruction: "", subject: "s", body: "b",
      status: "approved", version: 1, createdBy: "a", createdAt: "t", updatedAt: "t", approvedBy: "b", approvedAt: "t",
    });
    assert.equal(d.reply, null);
    const b = BrandSummarySchema.parse({ id: "b", name: "n", instagram: "", category: "", stage: "contacted", updatedAt: "t" });
    assert.equal(b.lastReplyAt, null);
  });

  test("stage suggestion: a real reply at Aday or İletişime geçildi only (AC-5, G-3)", () => {
    assert.equal(replyStageSuggestion("candidate", REPLY), true);
    assert.equal(replyStageSuggestion("contacted", REPLY), true);
    for (const s of ["negotiating", "agreed", "completed", "declined"] as const) {
      assert.equal(replyStageSuggestion(s, REPLY), false);
    }
    assert.equal(replyStageSuggestion("contacted", { ...REPLY, auto: true }), false);
    assert.equal(replyStageSuggestion("contacted", { ...REPLY, count: 0, lastFrom: null, lastAt: null }), false);
    assert.equal(replyStageSuggestion("contacted", null), false);
  });

  test("check response and new reason codes; window and timeout are fixed", () => {
    assert.equal(RepliesCheckResponseSchema.safeParse({ repliesCheckedAt: null, throttled: false }).success, true);
    assert.equal(RepliesCheckResponseSchema.safeParse({ repliesCheckedAt: "t", throttled: true, extra: 1 }).success, false);
    assert.equal(GmailReasonCodeSchema.safeParse("GMAIL_READ_NOT_GRANTED").success, true);
    assert.equal(GmailReasonCodeSchema.safeParse("REPLIES_CHECK_FAILED").success, true);
    assert.equal(REPLY_WINDOW_DAYS, 60);
    assert.equal(REPLY_CHECK_TIMEOUT_SECONDS, 30);
  });
});
