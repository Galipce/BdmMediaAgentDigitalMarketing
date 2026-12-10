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
  address: "thedidivibe@gmail.com",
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

  test("send input: only an optional force flag", () => {
    assert.equal(DraftSendInputSchema.safeParse({}).success, true);
    assert.equal(DraftSendInputSchema.safeParse({ force: true }).success, true);
    assert.equal(DraftSendInputSchema.safeParse({ to: "x@y.com" }).success, false);
    assert.equal(DraftSendInputSchema.safeParse({ cc: "x@y.com" }).success, false);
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
  });

  test("reason codes are fixed", () => {
    for (const c of ["GMAIL_NOT_LINKED", "GMAIL_BROKEN", "GMAIL_SEND_UNKNOWN", "DRAFT_ALREADY_SENT", "BRAND_EMAIL_MISSING"]) {
      assert.equal(GmailReasonCodeSchema.safeParse(c).success, true);
    }
    assert.equal(GmailReasonCodeSchema.safeParse("SOMETHING").success, false);
  });

  test("send blocker: every blocked case of AC-5, AC-6, AC-7a; null only when it can go", () => {
    const ok = { channel: "email", status: "approved", sendState: null, brandEmail: "is@marka.com", gmail: "linked", manager: true } as const;
    assert.equal(sendBlocker(ok), null);
    assert.equal(sendBlocker({ ...ok, channel: "dm" }), "dm");
    assert.equal(sendBlocker({ ...ok, status: "draft" }), "unapproved");
    assert.equal(sendBlocker({ ...ok, sendState: "sent" }), "sent");
    assert.equal(sendBlocker({ ...ok, sendState: "unknown" }), "unknown");
    assert.equal(sendBlocker({ ...ok, sendState: "sending" }), "sending");
    assert.equal(sendBlocker({ ...ok, manager: false }), "role");
    assert.equal(sendBlocker({ ...ok, brandEmail: "  " }), "no_email");
    assert.equal(sendBlocker({ ...ok, gmail: "not_linked" }), "not_linked");
    assert.equal(sendBlocker({ ...ok, gmail: "broken" }), "broken");
  });
});
