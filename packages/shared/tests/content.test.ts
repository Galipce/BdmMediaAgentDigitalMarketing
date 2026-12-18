import { test, describe } from "node:test";
import assert from "node:assert/strict";
import {
  BrandVoiceSchema,
  ContentChannelsSchema,
  ContentItemSchema,
  finalText,
  kindMediaOk,
  normalizeHashtags,
} from "../src/schemas/content.ts";

const ITEM = {
  id: "c1",
  kind: "reels",
  mediaIds: ["m1"],
  note: "Hafta sonu menemen",
  caption: "Sabahın en güzel sesi",
  hashtags: ["#menemen"],
  channels: ["ig", "fb"],
  version: 3,
  captionEdited: false,
  status: "draft",
  approvedText: null,
  approvedByEmail: null,
  approvedAt: null,
  createdByEmail: "a@b.co",
  createdAt: "2026-12-19T09:12:00Z",
  publications: [],
  aiRunning: false,
  deletable: true,
};

describe("spec 0023 content schemas", () => {
  test("kind ↔ media (R-3, AC-2)", () => {
    const img = { kind: "image" as const };
    const vid = { kind: "video" as const };
    assert.equal(kindMediaOk("post", [img]), true);
    assert.equal(kindMediaOk("post", [vid]), false);
    assert.equal(kindMediaOk("carousel", [img]), false);
    assert.equal(kindMediaOk("carousel", [img, vid]), true);
    assert.equal(kindMediaOk("carousel", Array(11).fill(img)), false);
    assert.equal(kindMediaOk("reels", [vid]), true);
    assert.equal(kindMediaOk("reels", [img]), false);
    assert.equal(kindMediaOk("story", [vid]), true);
    assert.equal(kindMediaOk("story", [img, vid]), false);
  });

  test("final text is caption + hashtags; a story has none (plan M-7)", () => {
    const tags = normalizeHashtags(["menemen", " #kahvaltı", "#MENEMEN", ""]);
    assert.deepEqual(tags, ["#menemen", "#kahvaltı"]);
    assert.equal(finalText("post", " Günaydın ", tags), "Günaydın\n\n#menemen #kahvaltı");
    assert.equal(finalText("story", "metin", tags), "");
  });

  test("item, brand voice and channels never carry a token or a link secret (AC-11)", () => {
    assert.equal(ContentItemSchema.safeParse(ITEM).success, true);
    assert.equal(ContentItemSchema.safeParse({ ...ITEM, accessToken: "x" }).success, false);
    assert.equal(ContentItemSchema.safeParse({ ...ITEM, kind: "video" }).success, false);
    assert.equal(ContentItemSchema.safeParse({ ...ITEM, channels: [] }).success, false);
    assert.equal(BrandVoiceSchema.safeParse({ tone: "", avoid: "", examples: [], canEdit: false }).success, true);
    assert.equal(BrandVoiceSchema.safeParse({ tone: "", avoid: "", examples: ["a", "b", "c", "d"], canEdit: true }).success, false);
    const ch = { ig: { available: true, reason: null, label: "@bademkahvaltievi" }, fb: { available: false, reason: "no_publish_permission_fb", label: null } };
    assert.equal(ContentChannelsSchema.safeParse(ch).success, true);
    assert.equal(ContentChannelsSchema.safeParse({ ...ch, linkedBy: "a@b.co" }).success, false);
  });
});
