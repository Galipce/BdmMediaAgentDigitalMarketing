// Spec 0015 web tests: a fake contacts API that keeps the server's order (primary first, then the
// order added) and its rules (five at most, one address once). Not a test file.
import type { Contact } from "@bdm/shared";
import { contact, failure } from "./brands-fixtures.ts";

export { contact };

export const PR = contact("c1", "pr@lavanta-ornek.com", true);
export const AYSE = contact("c2", "ayse@lavanta-ornek.com", false, "Ayşe Yılmaz — PR");
export const MERT = contact("c3", "mert@lavanta-ornek.com", false, "Mert Kaya");

const key = (e: string) => e.trim().toLowerCase();

/** `answer` may replace any call's result (a failure, a slow promise); `log` records the calls. */
export function fakeContacts(start: Contact[], answer?: (call: string) => unknown) {
  let list = start.map((c) => ({ ...c }));
  let n = list.length;
  const log: string[] = [];
  const ordered = () => [...list.filter((c) => c.primary), ...list.filter((c) => !c.primary)];
  const ok = () => ({ ok: true, data: { contacts: ordered() } });
  const api = {
    add: async (_w: string, _b: string, input: { email: string; name?: string }) => {
      log.push(`add ${input.email}`);
      const custom = answer?.("add");
      if (custom) return custom;
      if (list.length >= 5) return failure(409, "CONTACT_LIMIT", "Bir markada en fazla 5 iletişim kişisi olabilir. Yeni kişi için önce birini silin.");
      if (list.some((c) => key(c.email) === key(input.email))) return failure(409, "CONTACT_EMAIL_TAKEN", "Bu adres bu markanın kişilerinde zaten kayıtlı.");
      n += 1;
      list.push(contact(`c${n}`, input.email.trim(), list.length === 0, input.name ?? ""));
      return ok();
    },
    edit: async (_w: string, _b: string, id: string, input: { email?: string; name?: string }) => {
      log.push(`edit ${id} ${JSON.stringify(input)}`);
      const custom = answer?.("edit");
      if (custom) return custom;
      list = list.map((c) => (c.id === id ? { ...c, ...input } : c));
      return ok();
    },
    remove: async (_w: string, _b: string, id: string) => {
      log.push(`remove ${id}`);
      const custom = answer?.("remove");
      if (custom) return custom;
      const gone = list.find((c) => c.id === id);
      list = list.filter((c) => c.id !== id);
      if (gone?.primary && list.length > 0) list[0] = { ...list[0], primary: true };
      return ok();
    },
    makePrimary: async (_w: string, _b: string, id: string) => {
      log.push(`primary ${id}`);
      const custom = answer?.("primary");
      if (custom) return custom;
      list = list.map((c) => ({ ...c, primary: c.id === id }));
      return ok();
    },
  };
  return { api: api as never, log, current: () => ordered() };
}
