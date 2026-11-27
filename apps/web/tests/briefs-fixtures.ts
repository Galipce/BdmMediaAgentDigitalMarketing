/** Test data and a recording fake of `briefsApi` for spec 0009 web tests (not a test file). */
import type { BriefView } from "@bdm/shared";
import type { ApiResult } from "../src/lib/briefs-client.ts";
import type { BriefsApi } from "../src/components/briefs/briefs-panel.tsx";

export function brief(over: Partial<BriefView>): BriefView {
  return {
    id: "b1",
    title: "Kış koleksiyonu tanıtımı",
    description: "Yeni kış koleksiyonunu tanıtan doğal ışıkta dikey video.",
    category: "fashion",
    budgetCents: 1_800_000,
    deadline: "2030-12-12T14:00:00Z",
    status: "published",
    guidelines: ["İlk 3 saniyede ürünü gösterin"],
    createdAt: "2026-11-22T10:00:00Z",
    updatedAt: "2026-11-23T07:42:00Z",
    ...over,
  };
}

type Fn = (...args: never[]) => Promise<ApiResult<unknown>>;
export type FakeApi = BriefsApi & { calls: string[]; args: Partial<Record<keyof BriefsApi, unknown[]>> };

export function fakeApi(over: Partial<Record<keyof BriefsApi, Fn>>): FakeApi {
  const calls: string[] = [];
  const ok = <T,>(data: T) => async () => ({ ok: true as const, data });
  const defaults: Record<keyof BriefsApi, Fn> = {
    list: ok({ briefs: [] }),
    get: ok({ brief: brief({}) }),
    create: ok({ brief: brief({ status: "draft" }) }),
    edit: ok({ brief: brief({ status: "draft" }) }),
    transition: ok({ brief: brief({}) }),
    apply: ok({ application: { status: "active" } }),
    withdraw: ok({ application: { status: "withdrawn" } }),
    applicants: ok({ applicants: [] }),
    myApplications: ok({ applications: [] }),
  };
  const args: Partial<Record<keyof BriefsApi, unknown[]>> = {};
  const api = { calls, args } as unknown as Record<string, unknown>;
  for (const key of Object.keys(defaults) as (keyof BriefsApi)[]) {
    const impl = (over[key] ?? defaults[key]) as (...a: unknown[]) => Promise<ApiResult<unknown>>;
    api[key] = (...callArgs: unknown[]) => {
      calls.push(key === "list" ? `list:${(callArgs[0] as string | undefined) ?? "all"}` : key === "transition" ? `transition:${String(callArgs[1])}` : key);
      args[key] = callArgs;
      return impl(...callArgs);
    };
  }
  return api as unknown as FakeApi;
}
