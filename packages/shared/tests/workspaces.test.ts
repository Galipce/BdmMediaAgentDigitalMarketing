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

// Spec 0017 — the media library schemas live beside the workspace ones (plan 0017 R-9: no new test file).
import {
  MEDIA_LIMITS,
  MEDIA_MESSAGES,
  MediaEditInputSchema,
  MediaItemSchema,
  MediaReasonCodeSchema,
  MediaUploadInputSchema,
  foldKey,
  formatBytes,
  formatDuration,
  mediaEditProblems,
  mediaUploadProblem,
  tagsFromText,
} from "../src/schemas/media.ts";

describe("Spec 0017 media limits (AC-2, AC-3)", () => {
  const MB = 1024 * 1024;
  const GB = 1024 * MB;

  test("the fixed limits: 20 MB image, 500 MB video, 20 GB per company, 120 / 5 / 30", () => {
    assert.equal(MEDIA_LIMITS.imageMaxBytes, 20 * MB);
    assert.equal(MEDIA_LIMITS.videoMaxBytes, 500 * MB);
    assert.equal(MEDIA_LIMITS.workspaceQuotaBytes, 20 * GB);
    assert.equal(MEDIA_LIMITS.nameMax, 120);
    assert.equal(MEDIA_LIMITS.tagsMax, 5);
    assert.equal(MEDIA_LIMITS.tagMax, 30);
    assert.equal(MEDIA_LIMITS.uploadLinkMinutes, 10);
    assert.equal(MEDIA_LIMITS.downloadLinkMinutes, 5);
    assert.equal(MEDIA_LIMITS.staleUploadHours, 24);
  });

  test("upload pre-check: unsupported type, image over 20 MB, video over 500 MB, over the free space", () => {
    const free = 20 * GB;
    assert.equal(mediaUploadProblem({ type: "image/jpeg", size: 20 * MB }, free), null);
    assert.equal(mediaUploadProblem({ type: "video/quicktime", size: 500 * MB }, free), null);
    assert.deepEqual(mediaUploadProblem({ type: "application/pdf", size: 10 }, free), {
      code: "MEDIA_TYPE_UNSUPPORTED",
      message: MEDIA_MESSAGES.unsupported,
    });
    assert.equal(mediaUploadProblem({ type: "", size: 10 }, free)?.code, "MEDIA_TYPE_UNSUPPORTED");
    assert.equal(mediaUploadProblem({ type: "image/gif", size: 10 }, free)?.code, "MEDIA_TYPE_UNSUPPORTED");
    const img = mediaUploadProblem({ type: "image/png", size: 20 * MB + 1 }, free);
    assert.equal(img?.code, "MEDIA_TOO_LARGE");
    assert.match(img?.message ?? "", /^Görsel en fazla 20 MB olabilir \(bu dosya 20 MB\)\.$/);
    const vid = mediaUploadProblem({ type: "video/mp4", size: Math.round(1.2 * GB) }, free);
    assert.equal(vid?.message, "Video en fazla 500 MB olabilir (bu dosya 1,2 GB).");
    assert.deepEqual(mediaUploadProblem({ type: "image/webp", size: 11 }, 10), {
      code: "MEDIA_QUOTA_FULL",
      message: "Şirketin 20 GB alanı doldu; yeni dosya için önce dosya silin.",
    });
    assert.equal(mediaUploadProblem({ type: "image/webp", size: 10 }, 10), null);
  });

  test("upload input: name 1/120, size ≥ 1, the five types only, duration 0–24 h; null and unknown rejected", () => {
    const base = { name: "a.jpg", sizeBytes: 1, contentType: "image/jpeg" };
    const ok = (b: unknown) => MediaUploadInputSchema.safeParse(b).success;
    assert.equal(ok(base), true);
    assert.equal(ok({ ...base, name: "a".repeat(120) }), true);
    assert.equal(ok({ ...base, name: "a".repeat(121) }), false);
    assert.equal(ok({ ...base, name: "  " }), false);
    assert.equal(ok({ ...base, sizeBytes: 0 }), false);
    assert.equal(ok({ ...base, sizeBytes: 1.5 }), false);
    assert.equal(ok({ ...base, contentType: "image/gif" }), false);
    assert.equal(ok({ ...base, contentType: "video/quicktime", durationSeconds: 86400 }), true);
    assert.equal(ok({ ...base, durationSeconds: 86401 }), false);
    assert.equal(ok({ ...base, durationSeconds: -1 }), false);
    assert.equal(ok({ ...base, name: null }), false);
    assert.equal(ok({ ...base, workspaceId: "w" }), false);
  });

  test("edit rules: name 1/120, tags ≤ 5 each ≤ 30, the same tag once, comma separated", () => {
    assert.deepEqual(mediaEditProblems("a".repeat(120), ["t".repeat(30), "b", "c", "d", "e"]), {});
    assert.equal(mediaEditProblems(" ", []).name, "Dosya adı boş olamaz.");
    assert.equal(mediaEditProblems("a".repeat(121), []).name, "Dosya adı en fazla 120 karakter olabilir (şu an 121).");
    assert.equal(
      mediaEditProblems("a", ["a", "b", "c", "d", "e", "f"]).tags,
      "En fazla 5 etiket olabilir (şu an 6). Her etiket en fazla 30 karakter.",
    );
    assert.ok(mediaEditProblems("a", ["t".repeat(31)]).tags);
    assert.deepEqual(tagsFromText(" menü, yaz ,, MENÜ ,Işık, ışık "), ["menü", "yaz", "Işık"]);
    assert.equal(MediaEditInputSchema.safeParse({ tags: ["a", "b", "c", "d", "e", "f"] }).success, false);
    assert.equal(MediaEditInputSchema.safeParse({ tags: ["t".repeat(31)] }).success, false);
    assert.equal(MediaEditInputSchema.safeParse({ name: null }).success, false);
    assert.equal(MediaEditInputSchema.safeParse({ kind: "video" }).success, false);
  });

  test("Turkish folding for search: I, İ and ı are one letter", () => {
    assert.equal(foldKey("IŞIK"), foldKey("ışık"));
    assert.equal(foldKey("İkea"), "ikea");
    assert.equal(foldKey("ikea"), foldKey("IKEA"));
  });

  test("sizes and durations as the screens write them", () => {
    assert.equal(formatBytes(Math.round(2.4 * MB)), "2,4 MB");
    assert.equal(formatBytes(84 * MB), "84 MB");
    assert.equal(formatBytes(Math.round(3.2 * GB)), "3,2 GB");
    assert.equal(formatBytes(20 * GB), "20,0 GB");
    assert.equal(formatBytes(500), "1 KB");
    assert.equal(formatDuration(42), "0:42");
    assert.equal(formatDuration(3909), "1:05:09");
  });

  test("an item as the API returns it; the reason codes are fixed", () => {
    const item = {
      id: "m",
      name: "a.jpg",
      kind: "image",
      mime: "image/jpeg",
      sizeBytes: 10,
      tags: [],
      durationSeconds: null,
      width: 10,
      height: 10,
      uploadedBy: "a@o.com",
      uploadedAt: "2026-12-11T10:00:00Z",
      previewUrl: null,
    };
    assert.equal(MediaItemSchema.safeParse(item).success, true);
    assert.equal(MediaItemSchema.safeParse({ ...item, storageKey: "k" }).success, false);
    for (const code of ["MEDIA_TYPE_UNSUPPORTED", "MEDIA_TYPE_MISMATCH", "MEDIA_TOO_LARGE", "MEDIA_QUOTA_FULL", "MEDIA_NOT_FOUND"]) {
      assert.equal(MediaReasonCodeSchema.safeParse(code).success, true, code);
    }
  });
});
