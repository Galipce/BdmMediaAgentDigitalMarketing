"""Spec 0023 / ADR 0015: moving one channel's publication forward (plan 0023 steps 8–10; round 2 rules).

One publication row per channel. Every Meta step runs OUTSIDE any row lock, under a short lease taken in
a locked transaction (N-2): a background task and an `advance` request never both work on one row. A
publishing call (Instagram `media_publish`) is marked first (`attempt_at`, committed, H-2); its result is
written only for the same attempt; a mark older than 2 minutes is "unknown", never retried by itself; a
publication still waiting 30 minutes after its window opened expires (N-1, N-3, N-5). Polling waits ≥20 s
(Meta: once a minute is enough). Meta's own text is never stored or logged — fixed reasons only.

Slice 2a: Instagram. Facebook pages come in slice 2b.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from .clock import now_utc
from .config import get_instagram_oauth, get_token_key
from .content_rules import PUBLISH_WINDOW, STALE_ATTEMPT
from .media_store import MediaStore
from .meta_publish_client import PUBLISH_TIMEOUT_SECONDS, MetaPublishClient, MetaPublishFailure
from .models import ContentItem, ContentPublication, InstagramConnection, MediaItem
from .token_crypto import TokenCryptoError, decrypt_token

logger = logging.getLogger("bdm.api.content")
PROVIDER = "instagram"
LEASE = timedelta(seconds=60)
POLL_EVERY = timedelta(seconds=20)
PUBLISH_LINK_SECONDS = 3600  # ADR 0015 madde 4: made when needed, never stored or logged
BACKGROUND_SECONDS = 5 * 60
REASONS = {
    "META_BUSY": "meta_busy",
    "META_LIMIT": "limit",
    "META_PERMISSION": "no_publish_permission",
    "META_BROKEN": "connection_broken",
    "META_REFUSED": "meta_rejected",
    "META_UNAVAILABLE": "meta_unavailable",
}
sleep: Callable[[float], None] = time.sleep  # tests replace it


class _Stop(Exception):
    """Ends this step without touching Meta (another worker has it, nothing to do, or the row closed)."""


def _lock(db: Session, pub_id: str) -> ContentPublication | None:
    return (
        db.query(ContentPublication)
        .filter(ContentPublication.id == pub_id)
        .with_for_update()
        .populate_existing()  # Known trap: a locked read refreshes the row
        .one_or_none()
    )


def _close(db: Session, pub: ContentPublication, state: str, reason: str | None = None) -> None:
    pub.state, pub.reason = state, reason
    pub.attempt_at = None
    pub.lease_until = pub.lease_attempt = None
    pub.updated_at = now_utc()
    db.commit()
    logger.info("content publish outcome=%s channel=%s reason=%s", state, pub.channel, reason or "-")


def _token(db: Session, item: ContentItem, pub: ContentPublication) -> tuple[str | None, str | None]:
    """The connection's token, or a fixed reason. The share's connection must still be the one in use (L-6)."""
    conn = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == item.workspace_id).one_or_none()
    if conn is None or conn.linked_at != pub.linked_at or (pub.channel == "ig" and conn.ig_user_id != pub.target_id):
        return None, "connection_changed"
    if conn.status != "linked":
        return None, "connection_broken"
    key = get_token_key()
    if key is None or get_instagram_oauth() is None:
        return None, "meta_unavailable"
    try:
        return decrypt_token(key, PROVIDER, item.workspace_id, conn.token_enc), None
    except TokenCryptoError:
        return None, "connection_broken"


def _links(db: Session, item: ContentItem, store: MediaStore) -> list[tuple[MediaItem, str]] | None:
    """The frozen media, each with a 1-hour link; None when one is gone (R-7, L-6)."""
    ids = list(item.approved_media or [])
    rows = {m.id: m for m in db.query(MediaItem).filter(MediaItem.workspace_id == item.workspace_id, MediaItem.id.in_(ids)).all()}
    if any(i not in rows or rows[i].status != "ready" for i in ids):
        return None
    return [
        (rows[i], store.presign_get(rows[i].storage_key, PUBLISH_LINK_SECONDS, filename=rows[i].name,
                                    content_type=rows[i].mime, inline=True))
        for i in ids
    ]


def _ig_create(meta: MetaPublishClient, token: str, ig: str, kind: str, text: str,
               media: list[tuple[MediaItem, str]]) -> tuple[str, list[str]]:
    """The container(s) of one Instagram post; returns the container to publish and the children."""
    def one(m: MediaItem, url: str, extra: dict[str, str]) -> str:
        source = {"image_url": url} if m.kind == "image" else {"video_url": url}
        return meta.ig_container(token, ig, {**source, **extra})

    if kind == "carousel":
        children = [one(m, url, {"is_carousel_item": "true", **({"media_type": "VIDEO"} if m.kind == "video" else {})})
                    for m, url in media]
        parent = meta.ig_container(token, ig, {"media_type": "CAROUSEL", "children": ",".join(children), "caption": text})
        return parent, children
    m, url = media[0]
    if kind == "reels":
        return one(m, url, {"media_type": "REELS", "caption": text}), []
    if kind == "story":
        return one(m, url, {"media_type": "STORIES"}), []  # a story takes no caption
    return one(m, url, {"caption": text}), []


def advance(factory: Callable[[], Session], pub_id: str, meta: MetaPublishClient, *, end: float,
            store: MediaStore | None = None, allow_publish: bool = True) -> str:
    """One step of one publication. Returns its state afterwards (for the caller's loop)."""
    db = factory()
    try:
        return _advance(db, pub_id, meta, end=end, store=store, allow_publish=allow_publish)
    except _Stop:
        db.rollback()
        pub = db.get(ContentPublication, pub_id)
        return pub.state if pub else "failed"
    finally:
        db.close()


def _advance(db: Session, pub_id: str, meta: MetaPublishClient, *, end: float, store: MediaStore | None,
             allow_publish: bool) -> str:
    now = now_utc()
    pub = _lock(db, pub_id)
    if pub is None:
        raise _Stop
    item = db.get(ContentItem, pub.content_item_id)
    if item is None:
        raise _Stop
    if pub.state == "unknown" and pub.channel == "ig" and pub.container_id:
        return _resolve_unknown(db, pub, item, meta)
    if pub.state != "publishing":
        raise _Stop
    if pub.attempt_at is not None:
        if now - pub.attempt_at > STALE_ATTEMPT:
            _close(db, pub, "unknown", "no_answer")  # a publishing call that never reported back
            return "unknown"
        raise _Stop  # a publishing call is out right now (N-5: never expired under it)
    if pub.lease_until is not None and pub.lease_until > now:
        raise _Stop  # another worker holds this row (N-2)
    if now - pub.window_started_at > PUBLISH_WINDOW:
        _close(db, pub, "expired", "expired")
        return "expired"
    if pub.phase == "polling" and pub.last_polled_at and now - pub.last_polled_at < POLL_EVERY:
        raise _Stop
    token, reason = _token(db, item, pub)
    if token is None:
        _close(db, pub, "failed", reason)
        return "failed"
    media = _links(db, item, store) if store is not None and pub.phase == "start" else []
    if media is None or (pub.phase == "start" and store is None):
        _close(db, pub, "failed", "media_missing")
        return "failed"
    attempt, phase, kind, text = pub.attempt, pub.phase, item.kind, item.approved_text or ""
    container, target = pub.container_id, pub.target_id
    publishing = phase == "publish"
    if publishing and (not allow_publish or end - time.monotonic() < PUBLISH_TIMEOUT_SECONDS):
        raise _Stop  # N-4: never start a publishing call without its full time
    pub.lease_until, pub.lease_attempt = now + LEASE, attempt
    if publishing:
        pub.attempt_at = now  # H-2: the mark is committed before the call
    db.commit()  # the row lock ends here; Meta is called with no lock held

    update: dict[str, Any] = {}
    try:
        if phase == "start":
            parent, children = _ig_create(meta, token, target, kind, text, media)
            update = {"container_id": parent, "child_ids": children, "phase": "polling", "last_polled_at": None}
        elif phase == "polling":
            status = meta.ig_status(token, container or "")
            update = {"last_polled_at": now_utc()}
            if status == "FINISHED":
                update["phase"] = "publish"
            elif status == "PUBLISHED":
                update.update(state="published")
            elif status in ("ERROR", "EXPIRED"):
                update.update(state="failed", reason="meta_processing")
        else:
            media_id = meta.ig_publish(token, target, container or "", PUBLISH_TIMEOUT_SECONDS)
            update = {"state": "published", "remote_id": media_id, "permalink": meta.ig_permalink(token, media_id)}
    except MetaPublishFailure as failure:
        if failure.code == "META_UNKNOWN" and publishing:
            update = {"state": "unknown", "reason": "no_answer"}
        elif failure.code == "META_BUSY" and not publishing:
            update = {}  # a temporary failure of a step: tried again on the next pass
        else:
            update = {"state": "failed", "reason": REASONS.get(failure.code, "meta_rejected")}
    return _write(db, pub_id, attempt, phase, update)


def _write(db: Session, pub_id: str, attempt: int, phase: str, update: dict[str, Any]) -> str:
    """Only the attempt and phase this worker leased are written (compare-and-set, N-2/N-5)."""
    pub = _lock(db, pub_id)
    if pub is None or pub.attempt != attempt or pub.phase != phase:
        db.rollback()
        return pub.state if pub else "failed"
    if pub.state not in ("publishing", "unknown", "expired"):
        db.rollback()
        return pub.state
    for k, v in update.items():
        setattr(pub, k, v)
    if "state" in update and update["state"] != "publishing" or phase == "publish":
        pub.attempt_at = None
    pub.lease_until = pub.lease_attempt = None
    pub.updated_at = now_utc()
    state = pub.state
    db.commit()
    if state != "publishing":
        logger.info("content publish outcome=%s channel=%s reason=%s", state, pub.channel, pub.reason or "-")
    return state


def _resolve_unknown(db: Session, pub: ContentPublication, item: ContentItem, meta: MetaPublishClient) -> str:
    """N-6: an Instagram container that reports PUBLISHED settles "unknown" — a read, never a publish."""
    token, _ = _token(db, item, pub)
    container = pub.container_id
    pub_id, attempt, phase = pub.id, pub.attempt, pub.phase
    db.rollback()
    if token is None or container is None:
        return "unknown"
    try:
        status = meta.ig_status(token, container)
    except MetaPublishFailure:
        return "unknown"
    if status != "PUBLISHED":
        return "unknown"
    pub2 = _lock(db, pub_id)
    if pub2 is None or pub2.state != "unknown" or pub2.attempt != attempt or pub2.phase != phase:
        db.rollback()
        return pub2.state if pub2 else "failed"
    pub2.state, pub2.reason = "published", None
    pub2.updated_at = now_utc()
    db.commit()
    logger.info("content publish outcome=published channel=ig reason=container_published")
    return "published"


def run(factory: Callable[[], Session], item_id: str, meta: MetaPublishClient, store: MediaStore | None = None, *,
        seconds: float = BACKGROUND_SECONDS) -> None:
    """The background task of one share (ADR 0015 madde 3): its own session, ≤5 minutes, then the detail's
    `advance` and the 30-minute window take over. Never raises (N-9)."""
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            with factory() as db:
                ids = [p.id for p in db.query(ContentPublication).filter(
                    ContentPublication.content_item_id == item_id, ContentPublication.state == "publishing")]
            if not ids:
                return
            for pid in ids:
                advance(factory, pid, meta, end=end, store=store)
            sleep(2.0)
    except Exception as exc:  # noqa: BLE001 — a background task must not die loudly; type only
        logger.error("content publish task stopped: %s", type(exc).__name__)


def open_window(pub: ContentPublication, now: datetime) -> None:
    """A fresh 30-minute window and a new container for a retry (N-1)."""
    pub.state, pub.reason, pub.phase = "publishing", None, "start"
    pub.container_id, pub.child_ids, pub.remote_id, pub.permalink = None, [], None, None
    pub.attempt += 1
    pub.attempt_at = pub.lease_until = pub.lease_attempt = pub.last_polled_at = None
    pub.window_started_at = now
    pub.updated_at = now
