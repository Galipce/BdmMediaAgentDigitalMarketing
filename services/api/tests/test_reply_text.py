"""Spec 0017 R-9 / AC-8 (G-3, G-4): the reply text made ready for the model — cleaning (best effort),
masking (always), HTML as text, the 5000-character cut. Pure functions; no database."""

import base64
import time

from app.gmail_client import _message_text
from app.gmail_client import TEXT_READ_MAX
from app.reply_text import INPUT_MAX, html_to_text, mask, prepare

GMAIL_EN = """Hello,

Thanks, we like the idea. January works for us.

Best,
Ayşe

On Mon, Dec 8, 2026 at 10:12 AM thedidivibe <ornek@gmail.com> wrote:
> Merhaba Lavanta Kozmetik ekibi,
> thedidivibe ekibi"""

GMAIL_TR = """Merhaba,

Teşekkürler, ocakta çekim yapabiliriz.

8 Ara 2026 Pzt, 10:12 tarihinde thedidivibe <ornek@gmail.com>
şunu yazdı:
> Merhaba Lavanta Kozmetik ekibi,"""

OUTLOOK = """Merhaba,
Fiyat teklifinizi bekliyoruz.

________________________________
Kimden: thedidivibe <ornek@gmail.com>
Gönderildi: 8 Aralık 2026 Pazartesi 10:12
Kime: pr@lavanta-ornek.com
Konu: Yaz koleksiyonu için iş birliği

Merhaba Lavanta Kozmetik ekibi,"""

SIGNATURE = """Merhaba,
Ocak uygun.

--
Ayşe Yılmaz
PR Müdürü | Lavanta Kozmetik
+90 532 123 45 67
ayse.yilmaz@lavanta-ornek.com"""


def test_quoted_conversation_cut_en_tr_outlook():
    text, cut = prepare(GMAIL_EN, "")
    assert text == "Hello,\n\nThanks, we like the idea. January works for us.\n\nBest,\nAyşe"
    assert cut is False
    assert prepare(GMAIL_TR, "")[0] == "Merhaba,\n\nTeşekkürler, ocakta çekim yapabiliriz."
    assert prepare(OUTLOOK, "")[0] == "Merhaba,\nFiyat teklifinizi bekliyoruz."
    assert prepare("A\n-----Original Message-----\nFrom: x\nold", "")[0] == "A"
    assert prepare("Tamam.\n> eski satır\n>> daha eski\nSon.", "")[0] == "Tamam.\nSon."
    assert prepare("Olur.\n\niPhone'umdan gönderildi", "")[0] == "Olur."


def test_signature_cut_and_masking_even_when_cleaning_misses():
    text, _ = prepare(SIGNATURE, "Ayşe Yılmaz")
    assert text == "Merhaba,\nOcak uygun."
    # no signature marker: the cleaning misses it, the mask still hides name, phone and address (G-3)
    missed = SIGNATURE.replace("--\n", "")
    text, _ = prepare(missed, '"Ayşe Yılmaz"')
    for secret in ("Ayşe", "Yılmaz", "532", "123 45 67", "ayse.yilmaz", "lavanta-ornek.com"):
        assert secret not in text, secret
    assert "[AD] [AD]" not in text and "[AD]" in text
    assert "[TELEFON]" in text and "[E-POSTA]" in text
    assert "PR Müdürü | Lavanta Kozmetik" in text  # the company is not a person


def test_mask_rules():
    assert mask("Yazın: pr@lavanta-ornek.com, ya da <info@ornek.com.tr>.", "") == "Yazın: [E-POSTA], ya da <[E-POSTA]>."
    assert mask("Tel 0532 123 45 67 ya da (0212) 555-12-34", "") == "Tel [TELEFON] ya da [TELEFON]"
    assert mask("+90 532 1234567", "") == "[TELEFON]"
    # dates, prices and short numbers stay: the brand's answer needs them
    keep = "15.01.2027 tarihinde 25.000 TL, 3 reels ve 2 story; 2027 ocak; sipariş 12345"
    assert mask(keep, "") == keep
    # the display name: whole, each part, any case, Turkish i forms; not inside other words
    assert mask("AYŞE hanım, ayşe ve Ayşe Yılmaz; Yılmazlar değil", "Ayşe Yılmaz") == "[AD] hanım, [AD] ve [AD]; Yılmazlar değil"
    assert mask("IŞIL ve ışıl", "Işıl") == "[AD] ve [AD]"
    assert mask("Selam A.", "A") == "Selam A."  # one letter is no name


def test_html_reply_as_text_attachments_never_read():
    markup = (
        "<html><head><style>p{color:red}</style></head><body><p>Merhaba,</p><p>Ocak&nbsp;uygun &amp; hazırız.<br>"
        "Ayşe</p><script>alert(1)</script><div class=\"gmail_quote\">On ... wrote:<blockquote>eski</blockquote></div>"
        "</body></html>"
    )
    assert html_to_text(markup).split() == ["Merhaba,", "Ocak", "uygun", "&", "hazırız.", "Ayşe"]
    b64 = lambda s: base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")
    # text/plain first; then the HTML part; an attachment's data is never read (G-4)
    payload = {
        "mimeType": "multipart/mixed",
        "parts": [
            {"mimeType": "text/plain", "filename": "ek.txt", "body": {"data": b64("EK-METNI")}},
            {
                "mimeType": "multipart/alternative",
                "parts": [
                    {"mimeType": "text/html", "filename": "", "body": {"data": b64("<p>HTML</p>")}},
                    {"mimeType": "text/plain", "filename": "", "body": {"data": b64("DUZ METIN")}},
                ],
            },
            {"mimeType": "application/pdf", "filename": "teklif.pdf", "body": {"attachmentId": "a1"}},
        ],
    }
    assert _message_text(payload) == "DUZ METIN"
    payload["parts"][1]["parts"].pop()
    assert _message_text(payload).strip() == "HTML"
    assert _message_text({"mimeType": "application/pdf", "filename": "x.pdf", "body": {"attachmentId": "a"}}) == ""
    assert _message_text(None) == ""


def test_cut_to_5000_and_unstorable_characters():
    text, cut = prepare("a" * 5001, "")
    assert (len(text), cut) == (5000, True)
    text, cut = prepare("a" * 5000, "")
    assert (len(text), cut) == (5000, False)
    text, _ = prepare("Mer\x00haba\ud800 \x07ekip\r\nsatır", "")
    assert text == "Merhaba ekip\nsatır"
    assert prepare("\n\n  \n", "") == ("", False)
    assert prepare("> yalnızca alıntı", "") == ("", False)


def test_long_hostile_text_is_fast_review_f1():
    """Review round 1 F-1: the sender chooses the text. 200 000 characters of patterns that made the
    earlier regexes rescan the rest of the text from every position (minutes) finish in well under a
    second each; the bound below leaves room for a slow CI machine."""
    hostile = {
        "no spaces": "a" * 200_000,
        "unclosed script": "<script " * 25_000,
        "unclosed blockquote": "<blockquote " * 17_000,
        "div openings": "<div " * 40_000,
        "spaces before no newline": " " * 200_000,
        "at signs": "a@" * 100_000,
        "dots after at": "a@b." * 50_000,
        "lone brackets": "<" * 200_000,
        "digits": "1 " * 100_000,
    }
    for label, text in hostile.items():
        started = time.perf_counter()
        out, _ = prepare(text, "Ayşe Yılmaz")
        html_to_text(text)
        assert time.perf_counter() - started < 2.0, label
        assert len(out) <= 5000
    assert TEXT_READ_MAX == INPUT_MAX == 30_000
    # what lies beyond the first 30 000 characters is never looked at
    assert prepare("a " * 15_000 + "ornek@lavanta.com", "")[0].count("[E-POSTA]") == 0
    assert "[E-POSTA]" in prepare("ornek@lavanta.com " + "a " * 15_000, "")[0]
    # the HTML steps keep their meaning in one pass
    assert html_to_text("<p>a</p><script>x</script><p>b</p><script>y</SCRIPT ><p>c</p>").split() == ["a", "b", "c"]
    assert html_to_text("<p>a</p><blockquote>eski</blockquote><p>b</p><blockquote>açık").split() == ["a", "b", "açık"]
