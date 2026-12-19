"""Spec 0023 / ADR 0015: content of a company — brand voice, drafts, channels (plan 0023 step 3).

Access (R-12): every route reads the workspace through `load_workspace`, so a company the member has no
role in answers exactly like a missing one (0010); creator and local business companies alike. Editors
and managers write drafts; only a manager edits the brand voice (R-1); a viewer only reads (R-11).
Every write to a draft raises its `version` (plan N-12); an approved item never changes (AC-6).

The channels route (plan M-8, N-7) tells every role whether a channel can be chosen, with a fixed reason;
it never returns the token, the person who linked or an e-mail (0022 A-8). Permissions are read live from
the token at most once a minute per connection; a temporary failure is `permissions_unreadable`, never
"broken", and does not block a draft.
"""

from __future__ import annotations

import base64
import binascii
import logging
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from .access import Member, current_member, load_workspace, require_manager_role
from .ai_client import AIFailure, ContentAIClient, get_content_ai_client
from . import content_publish
from .clock import now_utc
from .config import get_instagram_oauth, get_token_key
from .content_rules import (
    AI_HASHTAGS_MAX,
    AI_HASHTAGS_MIN,
    AI_IMAGE_MAX_BYTES,
    AI_IMAGES_MAX,
    AI_IMAGES_TOTAL_MAX_BYTES,
    AI_TIMEOUT_SECONDS,
    AVOID_MAX,
    CHANNEL_REASON_MESSAGES,
    CHANNELS,
    DAILY_AI_LIMIT,
    EXAMPLE_MAX,
    EXAMPLES_MAX,
    KINDS,
    MESSAGES,
    NOTE_MAX,
    STATUS,
    TONE_MAX,
    Media,
    deletable,
    effective_state,
    final_text,
    kind_media_problem,
    media_channel_problem,
    normalize_hashtags,
    text_problem,
)
from .db import get_db, get_session_factory
from .errors import APIError
from .media_store import MediaStore, get_media_store
from .meta_publish_client import MetaPublishClient, MetaPublishFailure, get_meta_publish_client, permission_cache
from .meta_rules import PUBLISH_PERMISSIONS
from .models import (
    BrandVoice,
    ContentAIRun,
    ContentDailyUsage,
    ContentItem,
    ContentPublication,
    InstagramConnection,
    MediaItem,
    Workspace,
)
from .outreach_rules import turkey_day
from .token_crypto import TokenCryptoError, decrypt_token

logger = logging.getLogger("bdm.api.content")
router = APIRouter(prefix="/api/workspaces/{workspace_id}", tags=["content"])
PROVIDER = "instagram"  # the Meta connection's token is stored under this provider (spec 0018)


def content_error(code: str) -> APIError:
    return APIError(status_code=STATUS.get(code, 422), code=code, message=MESSAGES[code])


def require_writer(role: str) -> None:
    if role not in ("manager", "editor"):
        raise APIError(
            status_code=403,
            code="ROLE_FORBIDDEN",
            message="Bu işlem için bu şirkette Editör ya da Yönetici rolü gerekir.",
        )


# --- brand voice (R-1, AC-1) ---------------------------------------------------------------------


def voice_view(v: BrandVoice | None, role: str) -> dict[str, Any]:
    return {
        "tone": v.tone if v else "",
        "avoid": v.avoid if v else "",
        "examples": list(v.examples) if v else [],
        "canEdit": role == "manager",
    }


@router.get("/brand-voice")
def get_brand_voice(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, role = load_workspace(db, member, workspace_id)
    return {"brandVoice": voice_view(db.get(BrandVoice, ws.id), role)}


@router.put("/brand-voice")
def put_brand_voice(
    workspace_id: str,
    body: dict[str, Any] = Body(...),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = load_workspace(db, member, workspace_id)
    require_manager_role(role)
    tone, avoid, examples = body.get("tone", ""), body.get("avoid", ""), body.get("examples", [])
    if (
        not isinstance(tone, str)
        or not isinstance(avoid, str)
        or not isinstance(examples, list)
        or len(tone) > TONE_MAX
        or len(avoid) > AVOID_MAX
        or len(examples) > EXAMPLES_MAX
        or any(not isinstance(e, str) or not e.strip() or len(e) > EXAMPLE_MAX for e in examples)
    ):
        raise content_error("BRAND_VOICE_INVALID")
    voice = db.query(BrandVoice).filter(BrandVoice.workspace_id == ws.id).with_for_update().one_or_none()
    if voice is None:
        voice = BrandVoice(workspace_id=ws.id)
        db.add(voice)
    voice.tone, voice.avoid, voice.examples = tone.strip(), avoid.strip(), [e.strip() for e in examples]
    voice.updated_by_user_id, voice.updated_at = member.user.id, now_utc()
    db.commit()
    return {"brandVoice": voice_view(voice, role)}


# --- drafts (R-2…R-5, R-11) ----------------------------------------------------------------------


def find_item(db: Session, ws: Workspace, item_id: str, *, lock: bool = False) -> ContentItem:
    q = db.query(ContentItem).filter(ContentItem.id == item_id, ContentItem.workspace_id == ws.id)
    if lock:
        q = q.with_for_update().populate_existing()  # docs/conventions.md Known trap: a locked read refreshes
    item = q.one_or_none()
    if item is None:
        raise content_error("CONTENT_NOT_FOUND")
    return item


def load_media(db: Session, ws: Workspace, media_ids: list[str]) -> list[Media]:
    """The chosen media of this company, ready, in the given order; anything else is not found."""
    if not media_ids or len(set(media_ids)) != len(media_ids):
        raise content_error("CONTENT_KIND_MEDIA_MISMATCH")
    rows = {
        m.id: m
        for m in db.query(MediaItem).filter(MediaItem.workspace_id == ws.id, MediaItem.id.in_(media_ids)).all()
        if m.status == "ready"
    }
    if len(rows) != len(media_ids):
        raise content_error("CONTENT_MEDIA_NOT_FOUND")
    return [Media(m.id, m.kind, m.mime, m.size_bytes, m.duration_seconds) for m in (rows[i] for i in media_ids)]


def ai_running(db: Session, item_id: str) -> bool:
    run = db.get(ContentAIRun, item_id)
    return run is not None and now_utc() - run.started_at <= timedelta(seconds=AI_TIMEOUT_SECONDS + 5)


def publication_view(p: ContentPublication) -> dict[str, Any]:
    return {
        "channel": p.channel,
        "state": effective_state(p.state, p.attempt_at, p.window_started_at, now_utc()),
        "permalink": p.permalink,
        "reason": p.reason,
    }


def item_view(db: Session, item: ContentItem) -> dict[str, Any]:
    pubs = (
        db.query(ContentPublication)
        .filter(ContentPublication.content_item_id == item.id)
        .order_by(ContentPublication.channel.desc())
        .all()
    )
    views = [publication_view(p) for p in pubs]
    return {
        "id": item.id,
        "kind": item.kind,
        "mediaIds": list(item.media_ids),
        "note": item.note,
        "caption": item.caption,
        "hashtags": list(item.hashtags),
        "channels": list(item.channels),
        "version": item.version,
        "captionEdited": item.caption_edited,
        "status": item.status,
        "approvedText": item.approved_text,
        "approvedByEmail": item.approved_by_email,
        "approvedAt": item.approved_at.isoformat() if item.approved_at else None,
        "createdByEmail": item.created_by_email,
        "createdAt": item.created_at.isoformat(),
        "publications": views,
        "aiRunning": ai_running(db, item.id),
        "deletable": deletable(item.status, [v["state"] for v in views]),
    }


def parse_draft(body: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "kind" in body or not partial:
        if body.get("kind") not in KINDS:
            raise content_error("CONTENT_KIND_MEDIA_MISMATCH")
        out["kind"] = body["kind"]
    if "mediaIds" in body or not partial:
        ids = body.get("mediaIds")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise content_error("CONTENT_KIND_MEDIA_MISMATCH")
        out["media_ids"] = ids
    if "channels" in body or not partial:
        ch = body.get("channels")
        if not isinstance(ch, list) or not ch or any(c not in CHANNELS for c in ch) or len(set(ch)) != len(ch):
            raise content_error("CONTENT_CHANNEL_REQUIRED")
        out["channels"] = [c for c in CHANNELS if c in ch]
    if "note" in body:
        note = body["note"]
        if not isinstance(note, str) or len(note) > NOTE_MAX:
            raise content_error("CONTENT_TEXT_TOO_LONG")
        out["note"] = note.strip()
    if "caption" in body:
        if not isinstance(body["caption"], str):
            raise content_error("CONTENT_TEXT_TOO_LONG")
        out["caption"] = body["caption"]
    if "hashtags" in body:
        tags = body["hashtags"]
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise content_error("CONTENT_HASHTAG_INVALID")
        out["hashtags"] = normalize_hashtags(tags)
    return out


@router.get("/content")
def list_content(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    """R-11: newest first; read only (plan M-3) — the states shown are derived, nothing is written."""
    ws, _ = load_workspace(db, member, workspace_id)
    items = (
        db.query(ContentItem)
        .filter(ContentItem.workspace_id == ws.id)
        .order_by(ContentItem.created_at.desc())
        .limit(200)
        .all()
    )
    return {"items": [item_view(db, i) for i in items]}


@router.post("/content", status_code=201)
def create_content(
    workspace_id: str,
    body: dict[str, Any] = Body(...),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    data = parse_draft(body, partial=False)
    media = load_media(db, ws, data["media_ids"])
    if kind_media_problem(data["kind"], media):
        raise content_error("CONTENT_KIND_MEDIA_MISMATCH")
    caption, tags = data.get("caption", ""), data.get("hashtags", [])
    if (problem := text_problem(data["kind"], caption, tags)) is not None:
        raise content_error(problem)
    now = now_utc()
    item = ContentItem(
        workspace_id=ws.id,
        kind=data["kind"],
        media_ids=data["media_ids"],
        note=data.get("note", ""),
        caption=caption,
        hashtags=tags,
        channels=data["channels"],
        version=1,
        caption_edited=bool(caption or tags),
        status="draft",
        created_by_user_id=member.user.id,
        created_by_email=member.user.email,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.commit()
    return {"item": item_view(db, item)}


@router.get("/content/{item_id}")
def get_content(workspace_id: str, item_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, _ = load_workspace(db, member, workspace_id)
    return {"item": item_view(db, find_item(db, ws, item_id))}


@router.patch("/content/{item_id}")
def update_content(
    workspace_id: str,
    item_id: str,
    body: dict[str, Any] = Body(...),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    """AC-4: kind, media and order, note, caption, hashtags, channels. Every write raises `version`."""
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    data = parse_draft(body, partial=True)
    item = find_item(db, ws, item_id, lock=True)
    if item.status != "draft":
        raise content_error("CONTENT_NOT_EDITABLE")
    kind = data.get("kind", item.kind)
    media_ids = data.get("media_ids", list(item.media_ids))
    if ("kind" in data or "media_ids" in data) and kind_media_problem(kind, load_media(db, ws, media_ids)):
        raise content_error("CONTENT_KIND_MEDIA_MISMATCH")
    caption = data.get("caption", item.caption)
    tags = data.get("hashtags", list(item.hashtags))
    if (problem := text_problem(kind, caption, tags)) is not None:
        raise content_error(problem)
    if "caption" in data or "hashtags" in data:
        item.caption_edited = True
    item.kind, item.media_ids, item.caption, item.hashtags = kind, media_ids, caption, tags
    item.channels = data.get("channels", list(item.channels))
    item.note = data.get("note", item.note)
    item.version += 1
    item.updated_at = now_utc()
    db.commit()
    return {"item": item_view(db, item)}


@router.delete("/content/{item_id}", status_code=204)
def delete_content(workspace_id: str, item_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    """R-11 (plan L-5): a draft, or an approved item whose every channel failed or expired."""
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    item = find_item(db, ws, item_id, lock=True)
    states = [publication_view(p)["state"] for p in db.query(ContentPublication).filter(ContentPublication.content_item_id == item.id)]
    if not deletable(item.status, states):
        raise content_error("CONTENT_NOT_DELETABLE")
    if item.status == "approved":
        require_manager_role(role)
    db.delete(item)
    db.commit()
    return Response(status_code=204)


# --- channels (R-10, AC-9; plan M-8, N-7) --------------------------------------------------------


def granted_permissions(ws_id: str, conn: InstagramConnection, meta: MetaPublishClient, *, fresh: bool) -> frozenset[str] | None:
    """The token's permissions, or None when they cannot be read now (never "broken" for that)."""
    key = (ws_id, conn.linked_at.isoformat())
    if not fresh and (hit := permission_cache.get(key)) is not None:
        return hit
    token_key = get_token_key()
    if token_key is None or get_instagram_oauth() is None:
        return None
    try:
        token = decrypt_token(token_key, PROVIDER, ws_id, conn.token_enc)
        granted = meta.permissions(token)
    except (TokenCryptoError, MetaPublishFailure) as failure:
        logger.info("content permissions outcome=%s", getattr(failure, "code", "TOKEN_UNREADABLE"))
        return None
    permission_cache.put(key, granted)
    return granted


def channel_availability(db: Session, ws: Workspace, meta: MetaPublishClient, *, fresh: bool = False) -> dict[str, dict[str, Any]]:
    conn = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws.id).one_or_none()
    out: dict[str, dict[str, Any]] = {}
    granted = granted_permissions(ws.id, conn, meta, fresh=fresh) if conn is not None and conn.status == "linked" else None
    for ch, asset, label in (
        ("ig", conn.ig_user_id if conn else None, f"@{conn.username}" if conn and conn.username else None),
        ("fb", conn.page_id if conn else None, conn.page_name if conn else None),
    ):
        if conn is None or asset is None:
            out[ch] = {"available": False, "reason": "not_linked", "label": None}
        elif conn.status != "linked":
            out[ch] = {"available": False, "reason": "broken", "label": label}
        elif granted is None:
            out[ch] = {"available": True, "reason": "permissions_unreadable", "label": label}
        elif not PUBLISH_PERMISSIONS[ch] <= granted:
            out[ch] = {"available": False, "reason": f"no_publish_permission_{ch}", "label": label}
        else:
            out[ch] = {"available": True, "reason": None, "label": label}
    return out


@router.get("/content-channels")
def get_channels(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    meta: MetaPublishClient = Depends(get_meta_publish_client),
):
    ws, _ = load_workspace(db, member, workspace_id)
    channels = channel_availability(db, ws, meta)
    db.rollback()  # nothing was written; the Meta read ran outside any lock
    return {"channels": channels, "reasons": {k: v for k, v in CHANNEL_REASON_MESSAGES.items()}}


# --- AI preparation (R-4…R-6, AC-3…AC-5; plan step 4, M-9) ---------------------------------------

SAVE_MARGIN_SECONDS = 2.0
UNEXPECTED = "Beklenmeyen bir hata oluştu. Günlük hakkınızdan düşülmedi; lütfen tekrar deneyin."
ADVANCE_BUDGET_SECONDS = 25.0  # plan M-3
BODY_IMAGES_MAX_CHARS = 7_000_000  # base64 of the 5 MB limit, with room (plan N-10)


def check_images(images: Any) -> list[str]:
    """At most 4 base64 JPEGs, each ≤1.5 MB, together ≤5 MB (the same limits as ai-engine)."""
    if not isinstance(images, list) or len(images) > AI_IMAGES_MAX:
        raise content_error("CONTENT_AI_IMAGES_INVALID")
    if any(not isinstance(i, str) for i in images) or sum(len(i) for i in images) > BODY_IMAGES_MAX_CHARS:
        raise content_error("CONTENT_AI_IMAGES_INVALID")
    total = 0
    for data in images:
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise content_error("CONTENT_AI_IMAGES_INVALID") from None
        if not raw.startswith(b"\xff\xd8\xff") or len(raw) > AI_IMAGE_MAX_BYTES:
            raise content_error("CONTENT_AI_IMAGES_INVALID")
        total += len(raw)
    if total > AI_IMAGES_TOTAL_MAX_BYTES:
        raise content_error("CONTENT_AI_IMAGES_INVALID")
    return images


def used_today(db: Session, ws_id: str) -> int:
    row = db.get(ContentDailyUsage, (ws_id, turkey_day(now_utc())))
    return row.used if row else 0


def claim_ai_run(db: Session, ws_id: str, item_id: str) -> datetime:
    """R-6: one preparation per draft; a row older than the time limit is a crashed run."""
    db.execute(
        text(
            "INSERT INTO content_ai_runs (content_item_id, workspace_id, started_at) VALUES (:i, :w, :t) "
            "ON CONFLICT (content_item_id) DO NOTHING"
        ),
        {"i": item_id, "w": ws_id, "t": now_utc() - timedelta(seconds=AI_TIMEOUT_SECONDS + 6)},
    )
    run = db.query(ContentAIRun).filter(ContentAIRun.content_item_id == item_id).with_for_update().one()
    if now_utc() - run.started_at <= timedelta(seconds=AI_TIMEOUT_SECONDS + 5):
        db.rollback()
        raise content_error("CONTENT_AI_BUSY")
    started = now_utc()
    run.started_at = started
    db.commit()
    return started


def _our_run(db: Session, item_id: str, started: datetime):
    return db.query(ContentAIRun).filter(ContentAIRun.content_item_id == item_id, ContentAIRun.started_at == started)


def count_success(db: Session, ws_id: str) -> None:
    day = turkey_day(now_utc())
    db.execute(
        text(
            "INSERT INTO content_daily_usage (workspace_id, day, used) VALUES (:w, :d, 0) "
            "ON CONFLICT (workspace_id, day) DO NOTHING"
        ),
        {"w": ws_id, "d": day},
    )
    row = (
        db.query(ContentDailyUsage)
        .filter(ContentDailyUsage.workspace_id == ws_id, ContentDailyUsage.day == day)
        .with_for_update()
        .one()
    )
    if row.used >= DAILY_AI_LIMIT:
        raise content_error("CONTENT_AI_DAILY_LIMIT")
    row.used += 1


def model_input(ws: Workspace, item: ContentItem, voice: BrandVoice | None, images: list[str]) -> dict[str, Any]:
    """R-4: exactly the contract's fields — no token, e-mail, media id or link."""
    return {
        "companyName": ws.name[:120],
        "kind": item.kind,
        "note": item.note,
        "brandVoice": {
            "tone": voice.tone if voice else "",
            "avoid": voice.avoid if voice else "",
            "examples": list(voice.examples) if voice else [],
        },
        "images": images,
    }


def model_output(kind: str, answer: dict[str, Any]) -> tuple[str, list[str]] | None:
    caption, tags = answer.get("caption"), answer.get("hashtags")
    if not isinstance(caption, str) or not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        return None
    tags = normalize_hashtags(tags)
    if not caption.strip() or not AI_HASHTAGS_MIN <= len(tags) <= AI_HASHTAGS_MAX or text_problem(kind, caption, tags):
        return None
    return caption.strip(), tags


@router.post("/content/{item_id}/prepare")
def prepare_content(
    workspace_id: str,
    item_id: str,
    body: dict[str, Any] = Body(...),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ai: ContentAIClient = Depends(get_content_ai_client),
):
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    images = check_images(body.get("images", []))
    item = find_item(db, ws, item_id)
    if item.status != "draft":
        raise content_error("CONTENT_NOT_EDITABLE")
    if item.kind == "story":
        raise content_error("CONTENT_STORY_NO_TEXT")
    if item.caption_edited and body.get("confirmOverwrite") is not True:
        raise content_error("CONTENT_OVERWRITE_CONFIRM")  # AC-4: hand edits are never lost unasked
    if used_today(db, ws.id) >= DAILY_AI_LIMIT:
        raise content_error("CONTENT_AI_DAILY_LIMIT")
    ws_id, i_id, kind, version = ws.id, item.id, item.kind, item.version
    payload = model_input(ws, item, db.get(BrandVoice, ws_id), images)
    started = claim_ai_run(db, ws_id, i_id)  # committed: no lock is held during the AI call
    end = time.monotonic() + AI_TIMEOUT_SECONDS - SAVE_MARGIN_SECONDS
    outcome = "error"
    # From here on ANY failure releases the run and saves nothing; an unexpected one answers with a
    # fixed code and is never re-raised (no traceback with the caption as SQL parameters, Known traps).
    try:
        try:
            answer = ai.caption(payload, max(1.0, end - time.monotonic()))
        except AIFailure as failure:
            outcome = failure.code
            raise content_error("CONTENT_AI_FAILED") from None
        result = model_output(kind, answer)
        if result is None:
            outcome = "AI_BAD_OUTPUT"
            raise content_error("CONTENT_AI_FAILED")
        if time.monotonic() > end:
            outcome = "AI_TIMEOUT"  # past 60 seconds nothing is saved (R-6)
            raise content_error("CONTENT_AI_FAILED")
        now_item = (
            db.query(ContentItem)
            .filter(ContentItem.id == i_id, ContentItem.workspace_id == ws_id)
            .with_for_update()
            .populate_existing()
            .one_or_none()
        )
        if now_item is None or now_item.status != "draft" or now_item.version != version:
            outcome = "CONTENT_CHANGED"  # M-9: edited, shared or deleted meanwhile — the result is dropped
            raise content_error("CONTENT_CHANGED")
        count_success(db, ws_id)
        now_item.caption, now_item.hashtags = result
        now_item.caption_edited = False
        now_item.version += 1
        now_item.updated_at = now_utc()
        _our_run(db, i_id, started).delete(synchronize_session=False)
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
            _our_run(db, i_id, started).delete(synchronize_session=False)
            db.commit()
        except Exception as cleanup:  # noqa: BLE001 — logged by type only
            logger.error("content run not released: %s", type(cleanup).__name__)
        if isinstance(exc, APIError):
            logger.info("content prepare outcome=%s", outcome if outcome != "error" else exc.code)
            raise exc from None
        logger.error("content prepare failed unexpectedly: %s", type(exc).__name__)
        raise APIError(status_code=500, code="INTERNAL_ERROR", message=UNEXPECTED) from None
    logger.info("content prepare outcome=ok")
    return {"item": item_view(db, find_item(db, ws, i_id)), "remainingToday": max(0, DAILY_AI_LIMIT - used_today(db, ws_id))}


# --- sharing (R-7…R-10, AC-6…AC-9; plan steps 7–10, ADR 0015) -------------------------------------


def require_manager(role: str) -> None:
    require_manager_role(role)


def share_problem(code: str, reason: str) -> APIError:
    return APIError(status_code=422, code=code, message=CHANNEL_REASON_MESSAGES.get(reason, MESSAGES.get(code, "")))


@router.post("/content/{item_id}/share")
def share_content(
    workspace_id: str,
    item_id: str,
    background: BackgroundTasks,
    body: dict[str, Any] = Body(...),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    meta: MetaPublishClient = Depends(get_meta_publish_client),
    store: MediaStore | None = Depends(get_media_store),
):
    """Paylaş = onay (BR-5, R-7): only a manager; the version the approval screen showed must still be the
    draft's (H-1); the final text, media order and channels freeze in the same transaction."""
    ws, role = load_workspace(db, member, workspace_id)
    require_manager(role)
    expected = body.get("expectedVersion")
    if not isinstance(expected, int) or isinstance(expected, bool):
        raise content_error("CONTENT_CHANGED")
    # channels are read live first, outside any lock (N-7: never the cache at share time)
    available = channel_availability(db, ws, meta, fresh=True)
    db.rollback()
    item = find_item(db, ws, item_id, lock=True)
    if item.status != "draft":
        raise content_error("CONTENT_NOT_EDITABLE")  # also a second share or a double click (AC-8)
    if item.version != expected:
        raise content_error("CONTENT_CHANGED")
    media = load_media(db, ws, list(item.media_ids))
    if kind_media_problem(item.kind, media):
        raise content_error("CONTENT_KIND_MEDIA_MISMATCH")
    if (problem := text_problem(item.kind, item.caption, list(item.hashtags))) is not None:
        raise content_error(problem)
    channels = list(item.channels)
    if not channels:
        raise content_error("CONTENT_CHANNEL_REQUIRED")
    for ch in channels:
        a = available[ch]
        if not a["available"] or a["reason"] == "permissions_unreadable":
            raise share_problem("CONTENT_CHANNEL_UNAVAILABLE", a["reason"] or "not_linked")
        if (reason := media_channel_problem(item.kind, ch, media)) is not None:
            raise share_problem("CONTENT_CHANNEL_UNAVAILABLE", reason)
    conn = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws.id).one()
    now = now_utc()
    item.status = "approved"
    item.approved_text = final_text(item.kind, item.caption, list(item.hashtags))
    item.approved_media = list(item.media_ids)
    item.approved_channels = channels
    item.approved_by_user_id, item.approved_by_email, item.approved_at = member.user.id, member.user.email, now
    item.updated_at = now
    for ch in channels:
        db.add(ContentPublication(
            content_item_id=item.id, channel=ch, state="publishing", phase="start", attempt=1,
            window_started_at=now, target_id=conn.ig_user_id if ch == "ig" else conn.page_id,
            linked_at=conn.linked_at, updated_at=now,
        ))
    db.commit()
    logger.info("content share outcome=ok channels=%s", ",".join(channels))
    background.add_task(content_publish.run, get_session_factory(), item.id, meta, store)
    return {"item": item_view(db, find_item(db, ws, item_id))}


@router.post("/content/{item_id}/advance")
def advance_content(
    workspace_id: str,
    item_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    meta: MetaPublishClient = Depends(get_meta_publish_client),
    store: MediaStore | None = Depends(get_media_store),
):
    """The fallback when the background task is gone (ADR 0015 madde 3): editors and managers only (M-3),
    ≤25 s of Meta per request, at most one publishing call."""
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    item = find_item(db, ws, item_id)
    ids = [p.id for p in db.query(ContentPublication).filter(
        ContentPublication.content_item_id == item.id, ContentPublication.state.in_(("publishing", "unknown")))]
    db.rollback()
    end = time.monotonic() + ADVANCE_BUDGET_SECONDS
    published_once = False
    for pid in ids:
        if time.monotonic() >= end:
            break
        before = db.get(ContentPublication, pid)
        phase_before = before.phase if before else None
        db.rollback()
        content_publish.advance(get_session_factory(), pid, meta, end=end, store=store, allow_publish=not published_once)
        published_once = published_once or phase_before == "publish"
    return {"item": item_view(db, find_item(db, ws, item_id))}


def _publication(db: Session, item: ContentItem, channel: str) -> ContentPublication:
    if channel not in CHANNELS:
        raise content_error("CONTENT_NOT_FOUND")
    pub = (
        db.query(ContentPublication)
        .filter(ContentPublication.content_item_id == item.id, ContentPublication.channel == channel)
        .with_for_update()
        .populate_existing()
        .one_or_none()
    )
    if pub is None:
        raise content_error("CONTENT_NOT_FOUND")
    return pub


@router.post("/content/{item_id}/publications/{channel}/retry")
def retry_publication(
    workspace_id: str,
    item_id: str,
    channel: str,
    background: BackgroundTasks,
    body: dict[str, Any] = Body(default={}),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    meta: MetaPublishClient = Depends(get_meta_publish_client),
    store: MediaStore | None = Depends(get_media_store),
):
    """R-8: only a failed, expired or (with an explicit check) unknown channel; a published one never again.
    An Instagram container already published settles it instead of a second post (N-6, review M-2); a
    container that cannot be read refuses the retry. The state is checked again under the lock that writes
    (M-4). A reconnect of the same account or page carries over (M-1)."""
    ws, role = load_workspace(db, member, workspace_id)
    require_manager(role)
    item = find_item(db, ws, item_id)

    def retryable(p: ContentPublication) -> str:
        state = effective_state(p.state, p.attempt_at, p.window_started_at, now_utc())
        if state == "unknown" and body.get("confirmChecked") is not True:
            raise content_error("CONTENT_RETRY_CONFIRM")
        if state not in ("failed", "expired", "unknown"):
            raise content_error("CONTENT_NOT_RETRYABLE")
        if p.attempt_at is not None and state != "unknown":
            raise content_error("CONTENT_NOT_RETRYABLE")  # a publishing call is out right now
        return state

    pub = _publication(db, item, channel)
    retryable(pub)
    pub_id, has_container = pub.id, pub.channel == "ig" and bool(pub.container_id)
    published = None
    if has_container:
        db.rollback()  # Meta is read with no lock held
        published = content_publish.container_published(get_session_factory(), pub_id, meta)
        if published is None:
            raise content_error("CONTENT_RETRY_UNVERIFIED")
        pub = _publication(db, item, channel)
        retryable(pub)
    if published:
        pub.state, pub.reason, pub.attempt_at = "published", None, None
        pub.lease_until = pub.lease_attempt = None
        pub.updated_at = now_utc()
        db.commit()
        logger.info("content retry outcome=already_published channel=%s", channel)
        return {"item": item_view(db, find_item(db, ws, item_id))}
    conn = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws.id).one_or_none()
    target = None if conn is None else (conn.ig_user_id if channel == "ig" else conn.page_id)
    if conn is not None and target == pub.target_id:
        pub.linked_at = conn.linked_at  # M-1: the same account, reconnected
    content_publish.open_window(pub, now_utc())
    db.commit()
    logger.info("content retry outcome=ok channel=%s", channel)
    background.add_task(content_publish.run, get_session_factory(), item.id, meta, store)
    return {"item": item_view(db, find_item(db, ws, item_id))}


@router.post("/content/{item_id}/publications/{channel}/mark-published")
def mark_published(
    workspace_id: str,
    item_id: str,
    channel: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    """R-9: the manager looked at the channel and says it is there; only an unknown result."""
    ws, role = load_workspace(db, member, workspace_id)
    require_manager(role)
    item = find_item(db, ws, item_id)
    pub = _publication(db, item, channel)
    if effective_state(pub.state, pub.attempt_at, pub.window_started_at, now_utc()) != "unknown":
        raise content_error("CONTENT_NOT_RETRYABLE")
    pub.state, pub.reason, pub.attempt_at = "published", "marked_by_manager", None
    pub.lease_until = pub.lease_attempt = None
    pub.updated_at = now_utc()
    db.commit()
    return {"item": item_view(db, find_item(db, ws, item_id))}
