import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { BrandDetailResponseSchema, BrandEditSchema, BrandSchema, type Contact } from "../src/schemas/brands.ts";
import {
  CONTACT_LIMITS,
  ContactEditSchema,
  ContactInputSchema,
  ContactListResponseSchema,
  ContactReasonCodeSchema,
  contactKey,
  defaultChoices,
  pickRecipients,
} from "../src/schemas/contacts.ts";

const ok = (b: unknown) => ContactInputSchema.safeParse(b).success;

const C = (id: string, email: string, primary = false, name = ""): Contact => ({ id, email, name, primary });
const LIST = [C("p", "pr@lavanta-ornek.com", true), C("a", "ayse@lavanta-ornek.com", false, "Ayşe — PR"), C("m", "mert@lavanta-ornek.com")];

describe("Spec 0015 contact schemas (CB-2)", () => {
  test("e-mail required, 0012's e-mail rule, 254 at the limit", () => {
    assert.equal(ok({ email: "pr@lavanta-ornek.com" }), true);
    assert.equal(ok({ email: "pr.ekip+marka@lavanta-ornek.com.tr", name: "Ayşe — PR" }), true);
    assert.equal(ok({}), false);
    assert.equal(ok({ email: "" }), false);
    assert.equal(ok({ email: "   " }), false);
    assert.equal(ok({ email: "pr@lavanta" }), false);
    for (const bad of ["a@b.co?bcc=x@y.co", "a@b.co&body=x", "a#x@b.co", "a%40@b.co", "a/b@c.co", "a@b.co,c@d.co", "a@b.co;c@d.co"]) {
      assert.equal(ok({ email: bad }), false, bad);
    }
    assert.equal(ok({ email: "a".repeat(244) + "@ornek.com" }), true);
    assert.equal(ok({ email: "a".repeat(245) + "@ornek.com" }), false);
  });

  test("name optional, 60 accepted, 61 rejected; null and unknown fields rejected", () => {
    assert.equal(ok({ email: "a@b.co", name: "" }), true);
    assert.equal(ok({ email: "a@b.co", name: "n".repeat(CONTACT_LIMITS.nameMax) }), true);
    assert.equal(ok({ email: "a@b.co", name: "n".repeat(61) }), false);
    assert.equal(ok({ email: null }), false);
    assert.equal(ok({ email: "a@b.co", name: null }), false);
    assert.equal(ok({ email: "a@b.co", primary: true }), false);
    assert.equal(ContactEditSchema.safeParse({ name: "Mert — Pazarlama" }).success, true);
    assert.equal(ContactEditSchema.safeParse({ email: "pr@lavanta" }).success, false);
  });

  test("the duplicate key ignores case and surrounding spaces", () => {
    assert.equal(contactKey(" AYSE@Lavanta-ornek.com "), contactKey("ayse@lavanta-ornek.com"));
    assert.notEqual(contactKey("ayse@lavanta-ornek.com"), contactKey("ayse2@lavanta-ornek.com"));
  });

  test("G-2: editing a brand has no e-mail field; the brand carries contacts, not an e-mail", () => {
    assert.equal(BrandEditSchema.safeParse({ email: "pr@lavanta-ornek.com" }).success, false);
    assert.equal("email" in BrandSchema.shape, false);
    const brand = { id: "b", name: "L", instagram: "", category: "", stage: "candidate", updatedAt: "t", website: "", note: "", createdAt: "t" };
    assert.equal(BrandDetailResponseSchema.safeParse({ brand, history: [], contacts: LIST }).success, true);
    assert.equal(BrandDetailResponseSchema.safeParse({ brand, history: [] }).success, false);
    assert.equal(ContactListResponseSchema.safeParse({ contacts: [{ ...LIST[0], secret: 1 }] }).success, false);
  });

  test("reason codes are fixed", () => {
    for (const c of ["CONTACT_NOT_FOUND", "CONTACT_EMAIL_TAKEN", "CONTACT_LIMIT", "ROLE_FORBIDDEN"]) {
      assert.equal(ContactReasonCodeSchema.safeParse(c).success, true);
    }
    assert.equal(ContactReasonCodeSchema.safeParse("SOMETHING").success, false);
  });
});

describe("Spec 0015 recipient choice (C-3, CB-4)", () => {
  test("on opening the primary contact is To, the others are left out", () => {
    assert.deepEqual(defaultChoices(LIST), { p: "to", a: "none", m: "none" });
    assert.deepEqual(pickRecipients(LIST, defaultChoices(LIST)), { to: ["pr@lavanta-ornek.com"], cc: [], problem: null });
  });

  test("To and CC follow the list order; no To blocks the send", () => {
    assert.deepEqual(pickRecipients(LIST, { p: "to", a: "to", m: "cc" }), {
      to: ["pr@lavanta-ornek.com", "ayse@lavanta-ornek.com"],
      cc: ["mert@lavanta-ornek.com"],
      problem: null,
    });
    assert.equal(pickRecipients(LIST, { p: "none", a: "cc", m: "none" }).problem, "no_to");
    assert.equal(pickRecipients([], {}).problem, "no_to");
  });

  test("more than five recipients is refused", () => {
    const six = Array.from({ length: 6 }, (_, i) => C(`c${i}`, `k${i}@ornek.com`, i === 0));
    const all = Object.fromEntries(six.map((c, i) => [c.id, i < 3 ? "to" : "cc"] as const));
    assert.equal(pickRecipients(six, all).problem, "too_many");
    assert.equal(pickRecipients(six.slice(0, 5), all).problem, null);
  });
});
