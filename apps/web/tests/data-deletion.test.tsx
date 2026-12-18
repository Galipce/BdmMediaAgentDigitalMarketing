import { axeViolations } from "./dom-setup.ts";
import { describe, it } from "node:test";
import assert from "node:assert/strict";

/* Spec 0022 R-8 / AC-8 (G-7): Meta's "data deletion instructions" page names the Facebook page too and
   points at Ayarlar › Bağlı hesaplar. */

const React = await import("react");
const { render } = await import("@testing-library/react");
const page = await import("../src/app/veri-silme/page.tsx");

describe("Data deletion instructions (spec 0022)", () => {
  it("names the Facebook page, where to remove it and Meta's own setting", async () => {
    const { container, unmount } = render(React.createElement(page.default));
    const text = container.textContent!;
    assert.match(text, /Instagram ve Facebook sayfası verilerinin silinmesi/);
    assert.match(text, /Facebook sayfası da eklenmişse panel sayfanın yalnızca kimliğini ve adını saklar; takipçi sayısı\s+ekran açıldığında okunur ve saklanmaz\./);
    assert.match(text, /Ayarlar → Bağlı hesaplar/);
    assert.match(text, /Meta erişim bilgisi, Instagram hesabı ve Facebook sayfası bilgisi/);
    assert.match(text, /Meta Business Suite → Ayarlar → İşletme entegrasyonları/);
    assert.doesNotMatch(text, /Creator x Marka<\/strong> sekmesini/);
    assert.equal(page.metadata.title, "Meta verilerinin silinmesi — BDM Panel");
    assert.deepEqual(await axeViolations(container), []);
    unmount();
  });
});
