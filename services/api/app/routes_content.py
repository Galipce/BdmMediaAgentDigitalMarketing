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

import logging
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Body, Depends, Response
from sqlalchemy.orm import Session

from .access import Member, current_member, load_workspace, require_manager_role
from .clock import now_utc
from .config import get_instagram_oauth, get_token_key
from .content_rules import (
    AI_TIMEOUT_SECONDS,
    AVOID_MAX,
    CHANNEL_REASON_MESSAGES,
    CHANNELS,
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
    kind_media_problem,
    normalize_hashtags,
    text_problem,
)
from .db import get_db
from .errors import APIError
from .meta_publish_client import MetaPublishClient, MetaPublishFailure, get_meta_publish_client, permission_cache
from .meta_rules import PUBLISH_PERMISSIONS
from .models import BrandVoice, ContentAIRun, ContentItem, ContentPublication, InstagramConnection, MediaItem, Workspace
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
