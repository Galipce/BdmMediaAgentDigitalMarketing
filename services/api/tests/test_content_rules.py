"""Spec 0023 (plan 0023 step 2): the pure rules of content — kind ↔ media, final text, limits, channels,
delete rule and effective state. No database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.content_rules import (
    Media,
    deletable,
    effective_state,
    final_text,
    kind_media_problem,
    media_channel_problem,
    normalize_hashtags,
    text_problem,
)

JPG = Media("i1", "image", "image/jpeg", 2_000_000)
PNG = Media("i2", "image", "image/png", 2_000_000)
VID = Media("v1", "video", "video/mp4", 40_000_000, 24.0)
NOW = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("kind", "media", "ok"),
    [
        ("post", [JPG], True),
        ("post", [VID], False),
        ("post", [JPG, PNG], False),
        ("carousel", [JPG], False),
        ("carousel", [JPG, VID], True),
        ("carousel", [JPG] * 10, True),
        ("carousel", [JPG] * 11, False),
        ("reels", [VID], True),
        ("reels", [JPG], False),
        ("story", [JPG], True),
        ("story", [VID], True),
        ("story", [JPG, VID], False),
        ("video", [VID], False),
    ],
)
def test_kind_media(kind, media, ok):
    """R-3, AC-2."""
    assert (kind_media_problem(kind, media) is None) is ok


def test_final_text_and_story():
    """Plan M-7: caption and hashtags are one string; a story has none."""
    tags = normalize_hashtags(["menemen", " #kahvaltı ", "#Menemen", ""])
    assert tags == ["#menemen", "#kahvaltı"]
    assert final_text("post", " Günaydın ", tags) == "Günaydın\n\n#menemen #kahvaltı"
    assert final_text("post", "", tags) == "#menemen #kahvaltı"
    assert final_text("story", "metin", tags) == ""


def test_text_limits_on_final_text():
    """AC-4: 2.200 characters, 30 hashtags, 20 mentions — on caption and hashtags together."""
    assert text_problem("post", "a" * 2190, ["#bir", "#iki"]) == "CONTENT_TEXT_TOO_LONG"  # 2190 + 2 + 9 > 2200
    assert text_problem("post", "a" * 2180, ["#bir"]) is None
    assert text_problem("post", "", [f"#t{i}" for i in range(31)]) == "CONTENT_TOO_MANY_HASHTAGS"
    assert text_problem("post", "#a " * 20, [f"#t{i}" for i in range(11)]) == "CONTENT_TOO_MANY_HASHTAGS"
    assert text_problem("post", " ".join(f"@k{i}" for i in range(21)), []) == "CONTENT_TOO_MANY_MENTIONS"
    assert text_problem("post", "e-posta a@b.co değil", []) is None  # an address is not a mention
    assert text_problem("post", "", ["#iki kelime"]) == "CONTENT_HASHTAG_INVALID"
    assert text_problem("story", "a" * 5000, []) is None  # a story sends no text


def test_channel_limits():
    """AC-9: Meta's documented limits per channel."""
    assert media_channel_problem("post", "ig", [PNG]) == "ig_jpeg_only"
    assert media_channel_problem("post", "fb", [PNG]) is None
    assert media_channel_problem("post", "ig", [Media("i", "image", "image/jpeg", 9 * 1024 * 1024)]) == "image_too_large"
    assert media_channel_problem("carousel", "fb", [JPG, VID]) == "fb_carousel_images_only"
    assert media_channel_problem("carousel", "ig", [JPG, VID]) is None
    long_video = Media("v", "video", "video/mp4", 40_000_000, 120.0)
    assert media_channel_problem("reels", "ig", [long_video]) is None
    assert media_channel_problem("reels", "fb", [long_video]) == "video_duration"
    assert media_channel_problem("story", "ig", [long_video]) == "video_duration"
    assert media_channel_problem("reels", "ig", [Media("v", "video", "video/mp4", 301 * 1024 * 1024, 30.0)]) == "video_too_large"


def test_unknown_duration_left_to_meta():
    """Plan L-3: no duration, or an absurd one, is not refused here."""
    for seconds in (None, 0.0, -5.0, 10 * 24 * 3600.0):
        assert media_channel_problem("reels", "fb", [Media("v", "video", "video/mp4", 1000, seconds)]) is None


def test_delete_rule():
    """R-11: a draft, or an approved item with every channel failed/expired."""
    assert deletable("draft", [])
    assert deletable("approved", ["failed", "expired"])
    assert not deletable("approved", ["failed", "published"])
    assert not deletable("approved", ["unknown"])
    assert not deletable("approved", ["publishing"])


def test_effective_state():
    """N-8: a read derives expired/unknown without writing."""
    opened = NOW - timedelta(minutes=10)
    assert effective_state("publishing", None, opened, NOW) == "publishing"
    assert effective_state("publishing", None, NOW - timedelta(minutes=31), NOW) == "expired"
    assert effective_state("publishing", NOW - timedelta(minutes=3), opened, NOW) == "unknown"
    assert effective_state("publishing", NOW - timedelta(seconds=30), NOW - timedelta(minutes=40), NOW) == "publishing"
    assert effective_state("published", None, NOW - timedelta(days=1), NOW) == "published"
