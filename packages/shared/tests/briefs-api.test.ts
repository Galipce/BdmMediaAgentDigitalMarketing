import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  transitionBrief,
  BriefTransitionError,
  type Brief,
  type BriefStatus,
} from "../src/schemas/collab.ts";
import type { UserRole } from "../src/schemas/health.ts";

type FixtureCase = {
  name: string;
  brief: { status: BriefStatus; assignedCreatorId?: string; deliverableUrl?: string };
  to: BriefStatus;
  actor: { role: UserRole; userId: string };
  payload?: { assignedCreatorId?: string; deliverableUrl?: string };
  expect:
    | { code: string }
    | { status: BriefStatus; assignedCreatorId?: string; deliverableUrl?: string };
};

const here = dirname(fileURLToPath(import.meta.url));
const fixture = JSON.parse(
  readFileSync(join(here, "fixtures", "brief-transitions.json"), "utf8")
) as { cases: FixtureCase[] };

function baseBrief(c: FixtureCase): Brief {
  return {
    id: "brief-1",
    campaignId: "camp-1",
    brandId: "brand-a",
    title: "Fixture brief başlığı",
    description: "Fixture brief açıklaması, on karakterden uzun.",
    category: "tech",
    budgetCents: 10000,
    deadline: "2030-01-01T00:00:00.000Z",
    guidelines: [],
    createdAt: "2026-01-01T00:00:00.000Z",
    updatedAt: "2026-01-01T00:00:00.000Z",
    ...c.brief,
  };
}

describe("Plan 0009 R-2 — brief geçiş vaka tablosu TS kurallarıyla tutarlı", () => {
  test("tabloda en az 30 vaka ve benzersiz adlar var", () => {
    assert.ok(fixture.cases.length >= 30);
    const names = new Set(fixture.cases.map((c) => c.name));
    assert.equal(names.size, fixture.cases.length);
  });

  for (const c of fixture.cases) {
    test(`fixture TS ile tutarlı: ${c.name}`, () => {
      const input = baseBrief(c);
      if ("code" in c.expect) {
        const expectedCode = c.expect.code;
        assert.throws(
          () => transitionBrief(input, c.to, c.actor, c.payload),
          (err: unknown) => err instanceof BriefTransitionError && err.code === expectedCode
        );
      } else {
        const out = transitionBrief(input, c.to, c.actor, c.payload);
        assert.equal(out.status, c.expect.status);
        assert.equal(out.assignedCreatorId, c.expect.assignedCreatorId);
        assert.equal(out.deliverableUrl, c.expect.deliverableUrl);
      }
    });
  }
});
