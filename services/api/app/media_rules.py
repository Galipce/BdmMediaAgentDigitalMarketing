"""Spec 0017 rules for a company's media library. Pure functions: no database, no store, no HTTP.

The type of a file is read from its first bytes (R-3); the name the browser gave and the type it
declared are never evidence. Every rejection is a fixed reason code with a Turkish message; limits
mirror packages/shared/src/schemas/media.ts.
"""

from __future__ import annotations

import math
from typing import Any

from .config import MB, MEDIA_IMAGE_MAX_BYTES, MEDIA_VIDEO_MAX_BYTES
from .errors import APIError
from .field_rules import detail, null_and_unknown_details
from .workspace_rules import name_key, require_object, validation_failed

NAME_MAX = 120
TAGS_MAX = 5
TAG_MAX = 30
DURATION_MAX_SECONDS = 24 * 60 * 60
DIMENSION_MAX = 100_000
SNIFF_BYTES = 64

TYPES: dict[str, str] = {
    "image/jpeg": "image",
    "image/png": "image",
    "image/webp": "image",
    "video/mp4": "video",
    "video/quicktime": "video",
}
LABELS = {"image/jpeg": "JPG", "image/png": "PNG", "image/webp": "WebP", "video/mp4": "MP4", "video/quicktime": "MOV"}
MAX_BYTES = {"image": MEDIA_IMAGE_MAX_BYTES, "video": MEDIA_VIDEO_MAX_BYTES}

# ISO base media brands: QuickTime is "qt  "; MP4 is the ISO / MPEG-4 family (not audio-only M4A, not 3GP)
MOV_BRANDS = {b"qt  "}
MP4_BRANDS = {
    b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"iso7", b"iso8", b"iso9",
    b"mp41", b"mp42", b"avc1", b"M4V ", b"M4VH", b"M4VP", b"dash", b"mmp4", b"MSNV", b"XAVC", b"f4v ",
}
# old QuickTime files start with one of these atoms instead of "ftyp"
MOV_ATOMS = {b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot"}

MESSAGES = {
    "MEDIA_NOT_FOUND": "Dosya bulunamadı.",
    "MEDIA_TYPE_UNSUPPORTED": "Bu dosya türü desteklenmiyor. Görsel (JPG, PNG, WebP) ya da video (MP4, MOV) yükleyin.",
    "MEDIA_TYPE_MISMATCH": "Dosyanın içeriği uzantısıyla uyuşmuyor.",
    "MEDIA_QUOTA_FULL": "Şirketin 20 GB alanı doldu; yeni dosya için önce dosya silin.",
    "MEDIA_UPLOAD_INCOMPLETE": "Dosya depoya tam ulaşmadı. Lütfen yeniden yükleyin.",
    "MEDIA_STORE_UNAVAILABLE": "Medya deposuna şu an ulaşılamıyor. Lütfen biraz sonra tekrar deneyin.",
}
STATUS = {
    "MEDIA_NOT_FOUND": 404,
    "MEDIA_TYPE_UNSUPPORTED": 415,
    "MEDIA_TYPE_MISMATCH": 422,
    "MEDIA_TOO_LARGE": 413,
    "MEDIA_QUOTA_FULL": 409,
    "MEDIA_UPLOAD_INCOMPLETE": 409,
    "MEDIA_STORE_UNAVAILABLE": 503,
}


def media_error(code: str, message: str | None = None) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=message or MESSAGES[code])


def format_bytes(size: int) -> str:
    """As the screens write sizes: "2,4 MB", "84 MB", "1,2 GB" (shared formatBytes)."""
    gb = 1024 * MB
    if size >= gb:
        return f"{size / gb:.1f}".replace(".", ",") + " GB"
    if size >= 10 * MB:
        return f"{round(size / MB)} MB"
    if size >= MB // 10:
        return f"{size / MB:.1f}".replace(".", ",") + " MB"
    return f"{max(1, round(size / 1024))} KB"


def too_large(kind: str, size: int) -> APIError:
    label, limit = ("Görsel", "20 MB") if kind == "image" else ("Video", "500 MB")
    return media_error("MEDIA_TOO_LARGE", f"{label} en fazla {limit} olabilir (bu dosya {format_bytes(size)}).")


def sniff(head: bytes) -> str | None:
    """The type the content says, or None when it is none of the five (AC-2)."""
    if head[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        major = head[8:12]
        if major in MOV_BRANDS:
            return "video/quicktime"
        if major in MP4_BRANDS:
            return "video/mp4"
        box = int.from_bytes(head[0:4], "big")
        compatible = {head[i : i + 4] for i in range(16, min(box, len(head)) - 3, 4)}
        if compatible & MOV_BRANDS:
            return "video/quicktime"
        if compatible & MP4_BRANDS:
            return "video/mp4"
        return None
    if len(head) >= 8 and head[4:8] in MOV_ATOMS:
        return "video/quicktime"
    return None


def search_key(name: str, tags: list[str]) -> str:
    return "\n".join([name_key(name), *(name_key(t) for t in tags)])


def _text(value: Any, field: str, label: str, errors: list[dict[str, str]]) -> str | None:
    if not isinstance(value, str):
        errors.append(detail(field, "FIELD_TYPE", f"{label} metin olmalıdır."))
        return None
    if "\x00" in value:
        errors.append(detail(field, "FIELD_CHARS", f"{label} geçersiz bir karakter içeriyor."))
        return None
    return value.strip()


def _name(value: Any, errors: list[dict[str, str]]) -> str | None:
    name = _text(value, "name", "Dosya adı", errors)
    if name is None:
        return None
    if not name:
        errors.append(detail("name", "MEDIA_NAME_EMPTY", "Dosya adı boş olamaz."))
        return None
    if len(name) > NAME_MAX:
        errors.append(
            detail("name", "MEDIA_NAME_LENGTH", f"Dosya adı en fazla {NAME_MAX} karakter olabilir (şu an {len(name)}).")
        )
        return None
    return name


def _tags(value: Any, errors: list[dict[str, str]]) -> list[str] | None:
    if not isinstance(value, list):
        errors.append(detail("tags", "FIELD_TYPE", "Etiketler bir liste olmalıdır."))
        return None
    out: list[str] = []
    seen: set[str] = set()
    for raw in value:
        tag = _text(raw, "tags", "Etiket", errors)
        if tag is None:
            return None
        if not tag:
            errors.append(detail("tags", "MEDIA_TAG_EMPTY", "Etiket boş olamaz."))
            return None
        key = name_key(tag)
        if key not in seen:
            seen.add(key)
            out.append(tag)
    if len(out) > TAGS_MAX or any(len(t) > TAG_MAX for t in out):
        errors.append(
            detail(
                "tags",
                "MEDIA_TAGS_LIMIT",
                f"En fazla {TAGS_MAX} etiket olabilir (şu an {len(out)}). Her etiket en fazla {TAG_MAX} karakter.",
            )
        )
        return None
    return out


def _number(value: Any, field: str, low: float, high: float, integer: bool, errors: list[dict[str, str]]) -> Any:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    if ok and integer and not (isinstance(value, int) or (isinstance(value, float) and value.is_integer())):
        ok = False
    if ok and (not math.isfinite(value) or value < low or value > high):
        ok = False
    if not ok:
        errors.append(detail(field, "FIELD_RANGE", f"'{field}' geçerli bir sayı değil."))
        return None
    return int(value) if integer else float(value)


def validate_upload(body: Any) -> dict[str, Any]:
    """Start an upload: name, declared size and type; video length and image size as information."""
    data = require_object(body)
    fields = ("name", "sizeBytes", "contentType", "durationSeconds", "width", "height")
    errors = null_and_unknown_details(data, fields, ("id", "workspaceId", "kind", "tags"))
    out: dict[str, Any] = {}
    for f in ("name", "sizeBytes", "contentType"):
        if f not in data:
            errors.append(detail(f, "FIELD_REQUIRED", f"'{f}' alanı zorunludur."))
    if data.get("name") is not None:
        out["name"] = _name(data["name"], errors)
    if data.get("sizeBytes") is not None:
        out["size"] = _number(data["sizeBytes"], "sizeBytes", 1, 2**62, True, errors)
    for f, key, high in (("durationSeconds", "duration", DURATION_MAX_SECONDS),):
        if data.get(f) is not None:
            out[key] = _number(data[f], f, 0, high, False, errors)
    for f in ("width", "height"):
        if data.get(f) is not None:
            out[f] = _number(data[f], f, 1, DIMENSION_MAX, True, errors)
    content_type = data.get("contentType")
    if content_type is not None and not isinstance(content_type, str):
        errors.append(detail("contentType", "FIELD_TYPE", "'contentType' metin olmalıdır."))
    if errors:
        raise validation_failed(errors)
    if content_type not in TYPES:
        raise media_error("MEDIA_TYPE_UNSUPPORTED")
    kind = TYPES[content_type]
    if out["size"] > MAX_BYTES[kind]:
        raise too_large(kind, out["size"])
    out["mime"], out["kind"] = content_type, kind
    if kind == "image":
        out.pop("duration", None)
    return out


def validate_edit(body: Any) -> dict[str, Any]:
    """Edit a file's name or tags (AC-3); a field left out stays."""
    data = require_object(body)
    errors = null_and_unknown_details(
        data, ("name", "tags"), ("id", "kind", "mime", "sizeBytes", "uploadedBy", "uploadedAt", "previewUrl")
    )
    out: dict[str, Any] = {}
    if data.get("name") is not None:
        out["name"] = _name(data["name"], errors)
    if data.get("tags") is not None:
        out["tags"] = _tags(data["tags"], errors)
    if errors:
        raise validation_failed(errors)
    return out
