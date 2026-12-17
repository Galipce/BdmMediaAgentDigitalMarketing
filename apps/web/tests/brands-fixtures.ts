// Spec 0012 web tests: brands and a fake brands API. Not a test file.
import type { Brand, BrandDetailResponse, BrandEvent, BrandStage, BrandSummary, Contact, Workspace } from "@bdm/shared";

export const wsOf = (role: Workspace["role"]): Workspace => ({ id: "a", name: "thedidivibe", kind: "creator", description: "", role });

export function brand(id: string, name: string, stage: BrandStage, extra: Partial<Brand> = {}): Brand {
  return {
    id,
    name,
    instagram: "",
    category: "",
    stage,
    updatedAt: "2026-12-08T09:00:00Z",
    lastReplyAt: null, // spec 0016
    website: "",
    note: "",
    product: "", // spec 0019
    audience: "",
    tone: "",
    createdAt: "2026-12-08T09:00:00Z",
    ...extra,
  };
}

export const summary = (b: Brand): BrandSummary => ({
  id: b.id,
  name: b.name,
  instagram: b.instagram,
  category: b.category,
  stage: b.stage,
  updatedAt: b.updatedAt,
  lastReplyAt: b.lastReplyAt,
});

export const added = (b: Brand, by = "ece@ornek.com"): BrandEvent => ({ id: `${b.id}-e0`, from: null, to: b.stage, by, at: b.createdAt });

export const failure = (status: number, code: string, message: string, details: unknown[] = []) => ({
  ok: false as const,
  status,
  offline: false,
  code,
  message,
  details,
});
export const OFFLINE = { ok: false as const, status: 0, offline: true, code: "OFFLINE", message: "Sunucuya ulaşılamıyor. Bağlantınızı kontrol edip tekrar deneyin.", details: [] };

/** A contact of a brand (spec 0015); the first one made for a brand is its primary one. */
export const contact = (id: string, email: string, primary = false, name = ""): Contact => ({ id, email, name, primary });

/** An in-memory brands API; each method can be overridden. `log` records the calls. Spec 0015: the
 * detail carries the brand's contacts (`contacts`, by brand id); an e-mail given on create becomes
 * the primary contact (G-2). */
export function fakeApi(start: Brand[], overrides: Record<string, unknown> = {}, contacts: Record<string, Contact[]> = {}) {
  const brands = new Map(start.map((b) => [b.id, b]));
  const history = new Map<string, BrandEvent[]>(start.map((b) => [b.id, [added(b)]]));
  const people = new Map<string, Contact[]>(Object.entries(contacts));
  const log: string[] = [];
  const detail = (id: string): BrandDetailResponse => ({ brand: brands.get(id)!, history: history.get(id)!, contacts: people.get(id) ?? [] });
  const api = {
    list: async () => {
      log.push("list");
      return { ok: true, data: { brands: [...brands.values()].map(summary) } };
    },
    get: async (_w: string, id: string) => {
      log.push(`get ${id}`);
      return brands.has(id) ? { ok: true, data: detail(id) } : failure(404, "BRAND_NOT_FOUND", "Marka bulunamadı.");
    },
    create: async (_w: string, input: { name: string; stage?: BrandStage } & Record<string, string>) => {
      log.push(`create ${JSON.stringify(input)}`);
      const { email, ...fields } = input;
      const b = brand(`n${brands.size + 1}`, input.name, input.stage ?? "candidate", { ...fields, stage: input.stage ?? "candidate" } as Partial<Brand>);
      brands.set(b.id, b);
      if (email) people.set(b.id, [contact(`${b.id}-c1`, email, true)]);
      history.set(b.id, [added(b)]);
      return { ok: true, data: detail(b.id) };
    },
    edit: async (_w: string, id: string, input: Partial<Brand>) => {
      log.push(`edit ${id} ${JSON.stringify(input)}`);
      brands.set(id, { ...brands.get(id)!, ...input });
      return { ok: true, data: detail(id) };
    },
    stage: async (_w: string, id: string, to: BrandStage, expected: BrandStage) => {
      log.push(`stage ${id} ${expected}->${to}`);
      const b = brands.get(id)!;
      if (b.stage !== to) {
        history.set(id, [{ id: `${id}-e${history.get(id)!.length}`, from: b.stage, to, by: "ece@ornek.com", at: "2026-12-08T10:00:00Z" }, ...history.get(id)!]);
        brands.set(id, { ...b, stage: to });
      }
      return { ok: true, data: detail(id) };
    },
    remove: async (_w: string, id: string) => {
      log.push(`remove ${id}`);
      brands.delete(id);
      return { ok: true, data: null };
    },
    ...overrides,
  };
  return { api: api as never, log, brands, history };
}
