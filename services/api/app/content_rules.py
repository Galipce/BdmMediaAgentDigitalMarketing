"""Spec 0023 / ADR 0015: the rules of content (plan 0023 step 2).

Kind ↔ media (R-3), the final text that is shown, frozen and sent (plan M-7), Meta's per-channel limits
(AC-9; Meta documents read 2026-12-19), the reasons a channel cannot be chosen, the delete rule (R-11)
and the effective publication state a read derives without writing (N-8). Pure functions: no database,
no network. The same limits live in packages/shared `content.ts` for the panel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

KINDS = ("post", "carousel", "reels", "story")
CHANNELS = ("ig", "fb")
NOTE_MAX = 500
CAPTION_MAX = 2200  # Instagram: the whole text, caption and hashtags together
HASHTAGS_MAX = 30
MENTIONS_MAX = 20
AI_HASHTAGS_MIN, AI_HASHTAGS_MAX = 3, 15
CAROUSEL_MIN, CAROUSEL_MAX = 2, 10
TONE_MAX, AVOID_MAX, EXAMPLES_MAX, EXAMPLE_MAX = 1000, 500, 3, 2200
HASHTAG_MAX_CHARS = 100
DAILY_AI_LIMIT = 30
AI_TIMEOUT_SECONDS = 60
AI_IMAGES_MAX = 4
AI_IMAGE_MAX_BYTES = 1_500_000
AI_IMAGES_TOTAL_MAX_BYTES = 5_000_000
PUBLISH_WINDOW = timedelta(minutes=30)
STALE_ATTEMPT = timedelta(minutes=2)

_HASHTAG = re.compile(r"^#[^\s#@]{1,100}$")
_MENTION = re.compile(r"(?<![\w@])@[A-Za-z0-9._]{1,30}")

MB = 1024 * 1024


@dataclass(frozen=True)
class Media:
    """What the rules need of a media item (a `MediaItem` row or a test double)."""

    id: str
    kind: str  # image | video
    mime: str
    size_bytes: int
    duration_seconds: float | None = None


MESSAGES = {
    "CONTENT_NOT_FOUND": "İçerik bulunamadı.",
    "CONTENT_KIND_MEDIA_MISMATCH": "Seçilen medya bu içerik türüne uymuyor.",
    "CONTENT_MEDIA_NOT_FOUND": "Seçilen medyalardan biri bulunamadı ya da silinmiş.",
    "CONTENT_CHANNEL_REQUIRED": "En az bir kanal seçin.",
    "CONTENT_TEXT_TOO_LONG": "Metin çok uzun: açıklama ve etiketler birlikte en fazla 2.200 karakter olabilir.",
    "CONTENT_TOO_MANY_HASHTAGS": "En fazla 30 etiket kullanılabilir.",
    "CONTENT_TOO_MANY_MENTIONS": "En fazla 20 kişi etiketlenebilir (@).",
    "CONTENT_HASHTAG_INVALID": "Etiketler # ile başlamalı ve boşluk içermemeli.",
    "CONTENT_NOT_EDITABLE": "Paylaşılan içerik artık değiştirilemez.",
    "CONTENT_NOT_DELETABLE": "En az bir kanalda paylaşılmış içerik silinemez.",
    "CONTENT_CHANGED": "İçerik siz bakarken değişti. Son hali yüklendi; kontrol edip yeniden paylaşın.",
    "CONTENT_OVERWRITE_CONFIRM": "Metni elle değiştirdiniz. AI ile yeniden hazırlamak değişikliklerinizi siler; onaylayın.",
    "CONTENT_AI_DAILY_LIMIT": "Bugünkü 30 AI hazırlığı kullanıldı. Yarın yenilenir; metni elle yazabilirsiniz.",
    "CONTENT_AI_BUSY": "Bu taslak için AI zaten hazırlık yapıyor.",
    "CONTENT_AI_FAILED": "Taslak hazırlanamadı. Hakkınız düşmedi, taslağınız olduğu gibi duruyor.",
    "CONTENT_AI_IMAGES_INVALID": "AI'a gönderilen görseller geçersiz (en fazla 4 JPEG, her biri en fazla 1,5 MB).",
    "BRAND_VOICE_INVALID": "Marka sesi alanları sınırı aşıyor.",
    "CONTENT_STORY_NO_TEXT": "Hikâyede metin yoktur; AI hazırlığı gerekmez.",
    "CONTENT_CHANNEL_UNAVAILABLE": "Seçilen kanala şu an paylaşılamıyor.",
    "CONTENT_RETRY_CONFIRM": "Sonucu bilinmeyen paylaşımı yeniden denemeden önce kanalda yayında olmadığını kontrol edin ve onaylayın.",
    "CONTENT_NOT_RETRYABLE": "Bu kanal yeniden denenemez.",
    "CONTENT_RETRY_UNVERIFIED": "Instagram'da yayında olup olmadığı şu an doğrulanamadı; biraz sonra yeniden deneyin.",
}

STATUS = {
    "CONTENT_NOT_FOUND": 404,
    "CONTENT_MEDIA_NOT_FOUND": 422,
    "CONTENT_CHANGED": 409,
    "CONTENT_NOT_EDITABLE": 409,
    "CONTENT_NOT_DELETABLE": 409,
    "CONTENT_OVERWRITE_CONFIRM": 409,
    "CONTENT_AI_BUSY": 409,
    "CONTENT_AI_DAILY_LIMIT": 429,
    "CONTENT_AI_FAILED": 502,
    "CONTENT_RETRY_CONFIRM": 409,
    "CONTENT_NOT_RETRYABLE": 409,
    "CONTENT_RETRY_UNVERIFIED": 409,
}


def kind_media_problem(kind: str, media: list[Media]) -> str | None:
    """R-3: post 1 image; carousel 2–10 images and/or videos; reels 1 video; story 1 image or 1 video."""
    images = sum(1 for m in media if m.kind == "image")
    videos = sum(1 for m in media if m.kind == "video")
    ok = {
        "post": images == 1 and videos == 0,
        "carousel": CAROUSEL_MIN <= len(media) <= CAROUSEL_MAX,
        "reels": videos == 1 and images == 0,
        "story": len(media) == 1,
    }.get(kind, False)
    return None if ok else "CONTENT_KIND_MEDIA_MISMATCH"


def normalize_hashtags(tags: list[str]) -> list[str]:
    """Each tag gets one leading #, surrounding spaces go; duplicates (case-insensitive) are dropped."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in tags:
        tag = "#" + raw.strip().lstrip("#")
        key = tag.casefold()
        if tag != "#" and key not in seen:
            seen.add(key)
            out.append(tag)
    return out


def final_text(kind: str, caption: str, hashtags: list[str]) -> str:
    """Plan M-7: the one string shown at approval, frozen and sent. A story has no text."""
    if kind == "story":
        return ""
    caption = caption.strip()
    tags = " ".join(hashtags)
    return f"{caption}\n\n{tags}" if caption and tags else caption or tags


def text_problem(kind: str, caption: str, hashtags: list[str]) -> str | None:
    """AC-4: the limits hold on the final text (Instagram counts caption and hashtags together)."""
    if any(not _HASHTAG.match(t) for t in hashtags):
        return "CONTENT_HASHTAG_INVALID"
    text = final_text(kind, caption, hashtags)
    if len(text) > CAPTION_MAX:
        return "CONTENT_TEXT_TOO_LONG"
    if text.count("#") > HASHTAGS_MAX:
        return "CONTENT_TOO_MANY_HASHTAGS"
    if len(_MENTION.findall(text)) > MENTIONS_MAX:
        return "CONTENT_TOO_MANY_MENTIONS"
    return None


def _known(seconds: float | None) -> float | None:
    """Plan L-3: a duration the browser declared; none or an absurd one is unknown (left to Meta)."""
    return seconds if seconds is not None and 0 < seconds < 24 * 3600 else None


def media_channel_problem(kind: str, channel: str, media: list[Media]) -> str | None:
    """AC-9: Meta's documented limits, checked before sharing. A fixed reason, or None."""
    for m in media:
        seconds = _known(m.duration_seconds)
        if channel == "ig":
            if m.kind == "image" and m.mime != "image/jpeg":
                return "ig_jpeg_only"
            if m.kind == "image" and m.size_bytes > 8 * MB:
                return "image_too_large"
            if m.kind == "video" and kind == "story":
                if m.size_bytes > 100 * MB:
                    return "video_too_large"
                if seconds is not None and not 3 <= seconds <= 60:
                    return "video_duration"
            elif m.kind == "video":
                if m.size_bytes > 300 * MB:
                    return "video_too_large"
                if seconds is not None and not 3 <= seconds <= 15 * 60:
                    return "video_duration"
        else:
            if kind == "carousel" and m.kind == "video":
                return "fb_carousel_images_only"
            if m.kind == "image" and m.mime not in ("image/jpeg", "image/png"):
                return "fb_image_format"
            if m.kind == "image" and m.size_bytes > 10 * MB:
                return "image_too_large"
            if m.kind == "video" and kind == "reels" and seconds is not None and not 3 <= seconds <= 90:
                return "video_duration"
            if m.kind == "video" and kind == "story" and seconds is not None and seconds > 60:
                return "video_duration"
    return None


CHANNEL_REASON_MESSAGES = {
    "not_linked": "Bu kanal şirkete bağlı değil.",
    "broken": "Meta bağlantısı koptu; yeniden bağlanana kadar bu kanal seçilemez.",
    "no_publish_permission_ig": "Instagram'a paylaşım için yeniden bağlayın.",
    "no_publish_permission_fb": "Facebook sayfasına paylaşım için yeniden bağlayın.",
    "permissions_unreadable": "Meta izinleri şu an okunamadı; paylaşım anında yeniden denetlenir.",
    "page_token_unavailable": "Facebook sayfasına paylaşım şu an doğrulanamadı.",
    "ig_jpeg_only": "Instagram yalnızca JPEG görsel kabul ediyor.",
    "fb_image_format": "Facebook sayfası bu görsel biçimini kabul etmiyor (JPEG ya da PNG).",
    "fb_carousel_images_only": "Facebook sayfasında carousel yalnızca görsellerden oluşabilir.",
    "image_too_large": "Görsel bu kanal için çok büyük.",
    "video_too_large": "Video bu kanal için çok büyük.",
    "video_duration": "Video süresi bu kanalın sınırı dışında.",
}

# R-8: why a channel did not publish (fixed codes; Meta's own text is never kept)
PUBLICATION_REASON_MESSAGES = {
    "meta_busy": "Meta şu an yanıt vermiyor; yeniden deneyebilirsiniz.",
    "limit": "Meta'nın günlük paylaşım sınırına ulaşıldı.",
    "no_publish_permission": "Meta bağlantısında paylaşım izni yok; yeniden bağlayın.",
    "connection_broken": "Meta bağlantısı koptu; yeniden bağlayın.",
    "connection_changed": "Paylaşım sürerken Meta bağlantısı değişti.",
    "meta_rejected": "Meta içeriği kabul etmedi (biçim ya da içerik).",
    "meta_processing": "Meta medyayı işleyemedi.",
    "meta_unavailable": "Meta bağlantısı yapılandırılmamış.",
    "page_token_unavailable": "Facebook sayfasının erişim bilgisi alınamadı; yeniden bağlayın.",
    "media_missing": "Medyalardan biri silinmiş.",
    "expired": "30 dakika içinde paylaşılamadı.",
    "no_answer": "Meta zamanında cevap vermedi; kanalda kontrol edin.",
    "marked_by_manager": "Yönetici paylaşıldı olarak işaretledi.",
}


def deletable(status: str, states: list[str]) -> bool:
    """R-11 (plan L-5): a draft, or an approved item whose every channel failed or expired."""
    return status == "draft" or all(s in ("failed", "expired") for s in states)


def effective_state(state: str, attempt_at: datetime | None, window_started_at: datetime, now: datetime) -> str:
    """N-8: what a read shows without writing. A publishing call out for over 2 minutes is unknown; a
    publication still waiting 30 minutes after its window opened has expired."""
    if state != "publishing":
        return state
    if attempt_at is not None:
        return "unknown" if now - attempt_at > STALE_ATTEMPT else state
    return "expired" if now - window_started_at > PUBLISH_WINDOW else state
