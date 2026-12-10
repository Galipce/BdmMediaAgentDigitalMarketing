import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  DraftSendInputSchema,
  GmailConnectionSchema,
  GmailReasonCodeSchema,
  GmailRemoveResponseSchema,
  sendBlocker,
} from "../src/schemas/gmail.ts";
import { DraftSchema } from "../src/schemas/outreach.ts";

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
