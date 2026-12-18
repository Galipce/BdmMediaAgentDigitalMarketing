// Spec 0023 web tests: content items and a fake content API. Not a test file.
import type { BrandVoice, ContentItem } from "@bdm/shared";
import { failure } from "./brands-fixtures.ts";
import type { DraftInput } from "../src/lib/content-client.ts";

export function contentItem(id: string, extra: Partial<ContentItem> = {}): ContentItem {
  return {
    id,
    kind: "post",
    mediaIds: ["m1"],
    note: "",
    caption: "",
    hashtags: [],
    channels: ["ig"],
    version: 1,
    captionEdited: false,
    status: "draft",
    approvedText: null,
    approvedByEmail: null,
    approvedAt: null,
    createdByEmail: "mert@ornek.com",
    createdAt: "2026-12-19T09:12:00Z",
    publications: [],
    aiRunning: false,
    deletable: true,
    ...extra,
  };
}

export const CHANNELS = {
  channels: {
    ig: { available: true, reason: null, label: "@bademkahvaltievi" },
    fb: { available: false, reason: "no_publish_permission_fb", label: "Badem Kahvaltı & Gözleme Evi" },
  },
  reasons: { no_publish_permission_fb: "Facebook sayfasına paylaşım için yeniden bağlayın." },
};

export const AI_ANSWER = { caption: "Sabahın en güzel sesi: tavada cızırdayan menemen.", hashtags: ["#menemen", "#kahvaltı", "#haftasonu"] };

/** An in-memory content API; `log` records the calls, `overrides` replace a method. */
export function fakeContent(start: ContentItem[] = [], overrides: Record<string, unknown> = {}) {
  let items = [...start];
  const log: string[] = [];
  let voice: BrandVoice = { tone: "", avoid: "", examples: [], canEdit: true };
  let n = 1;
  const api = {
    list: async () => {
      log.push("list");
      return { ok: true as const, data: { items: [...items] } };
    },
    get: async (_w: string, id: string) => ({ ok: true as const, data: { item: items.find((i) => i.id === id)! } }),
    create: async (_w: string, input: DraftInput) => {
      log.push(`create ${input.kind} ${input.mediaIds?.join(",")} ${input.channels?.join(",")}`);
      const it = contentItem(`c${n++}`, { ...(input as Partial<ContentItem>) });
      items = [it, ...items];
      return { ok: true as const, data: { item: it } };
    },
    update: async (_w: string, id: string, input: DraftInput) => {
      log.push(`update ${id}`);
      const old = items.find((i) => i.id === id)!;
      const it = { ...old, ...(input as Partial<ContentItem>), version: old.version + 1, captionEdited: input.caption !== old.caption || old.captionEdited };
      items = items.map((i) => (i.id === id ? it : i));
      return { ok: true as const, data: { item: it } };
    },
    remove: async (_w: string, id: string) => {
      log.push(`remove ${id}`);
      items = items.filter((i) => i.id !== id);
      return { ok: true as const, data: null };
    },
    prepare: async (_w: string, id: string, images: string[], confirm = false) => {
      log.push(`prepare ${id} ${images.length} ${confirm}`);
      const old = items.find((i) => i.id === id)!;
      if (old.captionEdited && !confirm) return { ...failure(409, "CONTENT_OVERWRITE_CONFIRM", "Metni elle değiştirdiniz."), details: [] };
      const it = { ...old, ...AI_ANSWER, captionEdited: false, version: old.version + 1 };
      items = items.map((i) => (i.id === id ? it : i));
      return { ok: true as const, data: { item: it, remainingToday: 29 } };
    },
    channels: async () => ({ ok: true as const, data: CHANNELS }),
    voice: async () => ({ ok: true as const, data: { brandVoice: voice } }),
    saveVoice: async (_w: string, v: Omit<BrandVoice, "canEdit">) => {
      log.push(`saveVoice ${v.tone}`);
      voice = { ...v, canEdit: true };
      return { ok: true as const, data: { brandVoice: voice } };
    },
    ...overrides,
  };
  return { api, log, setVoice: (v: BrandVoice) => (voice = v) };
}
