"""Spec 0017 R-9 / ADR 0007: a brand's reply, made ready for the model. Pure functions: no database,
no network, no logging — the text lives in memory for one request and is never written anywhere.

Two independent steps:
1. Cleaning (best effort, G-3): the quoted earlier conversation and the signature block are cut at
   the known patterns; lines starting with ">" go.
2. Masking (always, whatever cleaning missed): e-mail addresses → [E-POSTA], phone numbers →
   [TELEFON], the replier's display name (whole and each part) → [AD].
Then at most 5000 characters; the caller is told when the text was cut.

Review round 1 F-1: the text is written by someone outside, so it is cut to INPUT_MAX characters before
any pattern runs, and every pattern is bounded: none may rescan the rest of the text from each
position (no open-ended `+`, `*` or `.*?` over text that need not contain its end).
"""

from __future__ import annotations

import html
import re

TEXT_MAX = 5000
# the most text (or HTML) any pattern ever sees; far above what a reply needs (F-1)
INPUT_MAX = 30_000

EMAIL_MARK = "[E-POSTA]"
PHONE_MARK = "[TELEFON]"
NAME_MARK = "[AD]"

# RFC 5321 lengths: local part ≤ 64, domain ≤ 255 — bounded, so a long run without "@" is linear (F-1)
_EMAIL = re.compile(r"[^\s@<>()\[\]\"',;:]{1,64}@[^\s@<>()\[\]\"',;:]{1,255}\.[A-Za-z]{2,24}")
# a run of digits with spaces, dashes or brackets, 9–15 digits (dates and prices with dots are not phones)
_PHONE = re.compile(r"(?<![\w+])\+?\(?\d[\d\s()\-]{7,22}\d(?!\w)")

_QUOTE_HEADERS = (
    re.compile(r"^[ \t]*On\b[^\n]{0,300}(?:\n[^\n]{0,300})?\bwrote:[ \t]*$", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^[^\n]{0,300}\btarihinde\b[^\n]{0,300}(?:\n[^\n]{0,300})?\byazdı:[ \t]*$", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^[ \t]*-{2,}\s*(?:Original Message|Orijinal İleti|Özgün İleti|Forwarded message|İletilen ileti)\s*-{2,}", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^[ \t]*_{10,}[ \t]*$", re.MULTILINE),
    re.compile(r"^[ \t]*(?:From|Kimden|Gönderen):[^\n]*\n(?:[^\n]*\n){0,4}?[ \t]*(?:Sent|Date|Tarih|Gönderildi|Gönderilme Tarihi):", re.IGNORECASE | re.MULTILINE),
)
_SIGNATURE = re.compile(r"^--[ \t]?$", re.MULTILINE)
_DEVICE_LINES = re.compile(
    r"^[ \t]*(?:Sent from my [^\n]{1,40}|iPhone'umdan gönderildi|iPad'imden gönderildi|Get Outlook for [^\n]{1,30}"
    r"|[^\n]{0,20}için Outlook'u edinin)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


_OPEN = {tag: re.compile(rf"<{tag}\b", re.IGNORECASE) for tag in ("script", "style", "head", "blockquote")}
_CLOSE = {tag: re.compile(rf"</{tag}\s{{0,20}}>", re.IGNORECASE) for tag in _OPEN}
_GMAIL_QUOTE = re.compile(r"<div[^>]{0,2000}class=[\"'][^\"'>]{0,2000}gmail_quote", re.IGNORECASE)


def _drop_elements(text: str, tag: str, replacement: str) -> str:
    """Each `<tag …>…</tag>` (up to the first close) becomes `replacement`, in one pass (F-1). An
    opening with no close after it stays as it is, and then no later opening can have one either."""
    out: list[str] = []
    pos = 0
    while (start := _OPEN[tag].search(text, pos)) is not None:
        end = _CLOSE[tag].search(text, start.end())
        if end is None:
            break
        out.append(text[pos : start.start()])
        out.append(replacement)
        pos = end.end()
    out.append(text[pos:])
    return "".join(out)


def html_to_text(markup: str) -> str:
    """G-4: an HTML reply as plain text — scripts, styles and quoted blocks out, tags out, entities read."""
    text = markup[:INPUT_MAX]
    for tag in ("script", "style", "head"):
        text = _drop_elements(text, tag, " ")
    text = _drop_elements(text, "blockquote", "\n")
    quote = _GMAIL_QUOTE.search(text)
    if quote is not None:  # Gmail's quoted conversation: everything from it on goes
        text = text[: quote.start()] + "\n"
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div|li|tr|h[1-6])\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]{0,2000}>", "", text)
    text = html.unescape(text)
    return text.replace("\xa0", " ")


def strip_quotes_and_signature(text: str) -> str:
    """Best effort (G-3): everything from the first quote header or signature marker on is cut."""
    cut = len(text)
    for pattern in (*_QUOTE_HEADERS, _SIGNATURE):
        m = pattern.search(text)
        if m is not None:
            cut = min(cut, m.start())
    text = text[:cut]
    text = _DEVICE_LINES.sub("", text)
    return "\n".join(line for line in text.split("\n") if not line.lstrip().startswith(">"))


def _name_pattern(name: str) -> str:
    """The name as a regex, any form of i matching any other (Turkish letters, docs/conventions.md)."""
    out = []
    for ch in name:
        out.append("[iıİI]" if ch in "iıİI" else re.escape(ch))
    return "".join(out)


def mask(text: str, sender_name: str) -> str:
    """Always applied, independent of the cleaning (AC-8)."""
    text = _EMAIL.sub(EMAIL_MARK, text)

    def phone(m: re.Match[str]) -> str:
        digits = sum(c.isdigit() for c in m.group(0))
        return PHONE_MARK if 9 <= digits <= 15 else m.group(0)

    text = _PHONE.sub(phone, text)
    name = " ".join(sender_name.replace('"', " ").split())
    parts = [name] if len(name) >= 2 else []
    parts += [p for p in name.split(" ") if len(p) >= 2 and p != name]
    for part in sorted(set(parts), key=len, reverse=True):
        text = re.sub(rf"(?<!\w){_name_pattern(part)}(?!\w)", NAME_MARK, text, flags=re.IGNORECASE)
    return text


def _storable(text: str) -> str:
    """NUL, lone surrogates and other control characters out (the model call is JSON; nothing stored)."""
    return "".join(c for c in text if (c >= " " or c in "\n\t") and not ("\ud800" <= c <= "\udfff"))


def prepare(text: str, sender_name: str) -> tuple[str, bool]:
    """The text the model may see, and whether it was cut to 5000 characters (R-13)."""
    text = _storable(text[:INPUT_MAX].replace("\r\n", "\n").replace("\r", "\n"))
    text = strip_quotes_and_signature(text)
    text = mask(text, sender_name)
    text = "\n".join(line.rstrip(" \t") for line in text.split("\n"))  # a regex here rescans long runs
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > TEXT_MAX:
        return text[:TEXT_MAX].rstrip(), True
    return text, False
