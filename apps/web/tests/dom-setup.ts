// Spec 0010 web tests: a jsdom window before React loads (import this file first, then import React
// dynamically). Not a test file.
import { JSDOM } from "jsdom";

export const dom = new JSDOM("<!doctype html><html><body><div id='root'></div></body></html>", { url: "http://localhost/" });
globalThis.window = dom.window as unknown as Window & typeof globalThis;
globalThis.self = dom.window as unknown as Window & typeof globalThis;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, "navigator", { value: dom.window.navigator, configurable: true, writable: true });
globalThis.HTMLElement = dom.window.HTMLElement;
(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

/** axe-core over a rendered element, in place (0 violations wanted). axe binds to the global window when it
 * loads, so the element must live in this file's document — as React Testing Library's containers do. */
export async function axeViolations(target: Element): Promise<string[]> {
  const axe = (await import("axe-core")).default;
  const res = await axe.run(target, { rules: { "color-contrast": { enabled: false } } });
  return res.violations.map((v) => v.id);
}
