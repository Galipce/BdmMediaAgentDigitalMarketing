import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  MeResponseSchema,
  MemberInputSchema,
  NewPasswordInputSchema,
  WorkspaceEditSchema,
  WorkspaceInputSchema,
  WorkspaceMembersResponseSchema,
  WORKSPACE_ROLE_LABELS,
} from "../src/schemas/workspaces.ts";

describe("Spec 0010 workspace schemas", () => {
  test("name 1 and 80 accepted, empty, blank and 81 rejected; description 500 / 501", () => {
    const ok = (b: unknown) => WorkspaceInputSchema.safeParse(b).success;
    assert.equal(ok({ name: "a", kind: "creator" }), true);
    assert.equal(ok({ name: "a".repeat(80), kind: "creator" }), true);
    assert.equal(ok({ name: "", kind: "creator" }), false);
    assert.equal(ok({ name: "   ", kind: "creator" }), false);
    assert.equal(ok({ name: "a".repeat(81), kind: "creator" }), false);
    assert.equal(ok({ name: "a", kind: "creator", description: "d".repeat(500) }), true);
    assert.equal(ok({ name: "a", kind: "creator", description: "d".repeat(501) }), false);
    assert.equal(ok({ name: "a", kind: "shop" }), false);
  });

  test("null is never a value; unknown fields are rejected", () => {
    assert.equal(WorkspaceInputSchema.safeParse({ name: null, kind: "creator" }).success, false);
    assert.equal(WorkspaceEditSchema.safeParse({ description: null }).success, false);
    assert.equal(WorkspaceInputSchema.safeParse({ name: "a", kind: "creator", owner: true }).success, false);
    assert.equal(NewPasswordInputSchema.safeParse({ newPassword: null }).success, false);
  });

  test("member input follows the 0008 rules", () => {
    const base = { email: " Ece@Ornek.com ", temporaryPassword: "geciciSifre1" };
    const parsed = MemberInputSchema.parse(base);
    assert.equal(parsed.email, "ece@ornek.com");
    assert.equal(MemberInputSchema.safeParse({ ...base, temporaryPassword: "kisa" }).success, false);
    assert.equal(MemberInputSchema.safeParse({ ...base, temporaryPassword: "a".repeat(129) }).success, false);
    assert.equal(
      MemberInputSchema.safeParse({ ...base, workspaces: [{ workspaceId: "w", role: "admin" }] }).success,
      false
    );
  });

  test("/api/me and workspace members responses as the API returns them", () => {
    const me = MeResponseSchema.parse({
      user: { id: "u", email: "s@o.com", role: "creator", isOwner: true, mustChangePassword: false, createdAt: "x" },
      organization: { name: "BDM Media" },
      workspaces: [{ id: "w", name: "thedidivibe", kind: "creator", description: "", role: "manager" }],
    });
    assert.equal(me.workspaces[0].role, "manager");
    assert.equal(MeResponseSchema.safeParse({ ...me, organization: null }).success, true);
    const members = WorkspaceMembersResponseSchema.parse({
      members: [{ id: "u", email: "s@o.com", role: "manager", isOwner: true }],
      candidates: [{ id: "v", email: "a@o.com" }],
    });
    assert.equal(members.candidates.length, 1);
    assert.deepEqual(WORKSPACE_ROLE_LABELS, { manager: "Yönetici", editor: "Editör", viewer: "İzleyici" });
  });
});
