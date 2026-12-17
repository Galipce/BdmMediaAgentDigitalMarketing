"""Spec 0017: a company's media library (ADR 0008).

Any role in the workspace reads and downloads; editors and managers upload and edit; only a manager
deletes (R-2); an editor may give back only its own upload that never finished (review F-3). A workspace with no role answers as a missing one (0010). Files go from the browser
straight to the store with a signed PUT: the upload is first reserved here under the workspace row
lock, so two uploads at once can never pass the 20 GB (R-6a); `complete` then reads the real size and
the first bytes from the store, and only a file whose content is the declared type becomes `ready`.

Store failures are logged by type name only; the store's keys never reach a log or a response.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any, NoReturn

from fastapi import APIRouter, Body, Depends, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from .access import Member, current_member, load_workspace, require_manager_role
from .clock import now_utc
from .config import (
    MEDIA_DOWNLOAD_LINK_SECONDS,
    MEDIA_STALE_UPLOAD_HOURS,
    MEDIA_UPLOAD_LINK_SECONDS,
    MEDIA_UPLOAD_PREFIX,
    MEDIA_WORKSPACE_QUOTA_BYTES,
)
from .db import get_db
from .media_rules import SNIFF_BYTES, media_error, search_key, sniff, validate_edit, validate_upload
from .media_store import MediaStore, StoreFailure, get_media_store
from .models import MediaItem, Workspace, generate_uuid7
from .routes_brands import require_writer
from .workspace_rules import name_key

logger = logging.getLogger("bdm.api.media")

router = APIRouter(prefix="/api/workspaces/{workspace_id}/media", tags=["media"])

HELD = ("uploading", "ready")  # what counts against the company's space


def _iso(dt: Any) -> str | None:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt is not None else None


def _store(store: MediaStore | None) -> MediaStore:
    if store is None:
        raise media_error("MEDIA_STORE_UNAVAILABLE")
    return store


def _payload(item: MediaItem, preview: str | None = None) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "kind": item.kind,
        "mime": item.mime,
        "sizeBytes": item.size_bytes,
        "tags": list(item.tags or []),
        "durationSeconds": item.duration_seconds,
        "width": item.width,
        "height": item.height,
        "uploadedBy": item.uploaded_by_email,
        "uploadedAt": _iso(item.ready_at or item.created_at),
        "previewUrl": preview,
    }


def _preview(store: MediaStore | None, item: MediaItem) -> str | None:
    """Images only, ready only: a five-minute link made for this answer (R-6)."""
    if store is None or item.kind != "image" or item.status != "ready":
        return None
    try:
        return store.presign_get(
            item.storage_key, MEDIA_DOWNLOAD_LINK_SECONDS, filename=item.name, content_type=item.mime, inline=True
        )
    except StoreFailure as exc:
        logger.warning("media preview link failed: %s", exc.kind)
        return None


def _used(db: Session, workspace_id: str) -> int:
    total = (
        db.query(func.coalesce(func.sum(MediaItem.size_bytes), 0))
        .filter(MediaItem.workspace_id == workspace_id, MediaItem.status.in_(HELD))
        .scalar()
    )
    return int(total or 0)


def _usage(db: Session, workspace_id: str) -> dict[str, int]:
    return {"usedBytes": _used(db, workspace_id), "limitBytes": MEDIA_WORKSPACE_QUOTA_BYTES}


def _remove_object(db: Session, store: MediaStore, item_id: str, key: str) -> bool:
    """The record is already out of sight; the stored file goes now, or stays `deleting` for a retry.
    Plain statements by id (review F-4): a row another request removed meanwhile is no error."""
    try:
        store.delete(key)
    except StoreFailure as exc:
        logger.warning("media object delete failed, kept for retry: %s", exc.kind)
        db.query(MediaItem).filter(MediaItem.id == item_id).update({"status": "deleting"}, synchronize_session=False)
        db.commit()
        return False
    db.query(MediaItem).filter(MediaItem.id == item_id).delete(synchronize_session=False)
    db.commit()
    return True


def _sweep(db: Session, store: MediaStore | None, workspace_id: str) -> None:
    """R-6a / plan R-8: uploads never completed in 24 hours and deletes the store refused before."""
    if store is None:
        return
    cutoff = now_utc() - timedelta(hours=MEDIA_STALE_UPLOAD_HOURS)
    due = (MediaItem.workspace_id == workspace_id) & (
        ((MediaItem.status == "uploading") & (MediaItem.created_at < cutoff)) | (MediaItem.status == "deleting")
    )
    ids = [row.id for row in db.query(MediaItem.id).filter(due).limit(50).all()]
    for item_id in ids:
        # review F-4: each row is claimed for itself; one another request is clearing is skipped, and
        # the lock is held until the row is gone or marked
        item = db.query(MediaItem).filter(MediaItem.id == item_id, due).with_for_update(skip_locked=True).one_or_none()
        if item is None:
            db.rollback()
            continue
        key = item.storage_key  # held by the lock; a failed delete marks it `deleting`
        if not _remove_object(db, store, item_id, key):
            break  # the store is not answering: the rest waits for a later request, this one answers now


def _find(db: Session, ws: Workspace, media_id: str, *, statuses: tuple[str, ...] = ("ready",), lock: bool = False) -> MediaItem:
    q = db.query(MediaItem).filter(
        MediaItem.id == media_id, MediaItem.workspace_id == ws.id, MediaItem.status.in_(statuses)
    )
    if lock:
        q = q.with_for_update()
    item = q.one_or_none()
    if item is None:
        db.rollback()
        raise media_error("MEDIA_NOT_FOUND")
    return item


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("")
def list_media(
    workspace_id: str,
    q: str = "",
    kind: str = "",
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    store: MediaStore | None = Depends(get_media_store),
):
    ws, _role = load_workspace(db, member, workspace_id)
    _sweep(db, store, ws.id)
    query = db.query(MediaItem).filter(MediaItem.workspace_id == ws.id, MediaItem.status == "ready")
    if kind in ("image", "video"):
        query = query.filter(MediaItem.kind == kind)
    needle = name_key(q.replace("\x00", "").strip())[:200]
    if needle:
        query = query.filter(MediaItem.search_key.like(_like(needle), escape="\\"))
    items = query.order_by(MediaItem.ready_at.desc(), MediaItem.id.desc()).all()
    return {"items": [_payload(i, _preview(store, i)) for i in items], "usage": _usage(db, ws.id)}


@router.post("/uploads", status_code=201)
def start_upload(
    workspace_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    store: MediaStore | None = Depends(get_media_store),
):
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    data = validate_upload(body)
    s = _store(store)
    _sweep(db, s, ws.id)
    # the workspace row queues uploads of this company: the space check and the reservation are one step
    db.query(Workspace).filter(Workspace.id == ws.id).with_for_update().one()
    if _used(db, ws.id) + data["size"] > MEDIA_WORKSPACE_QUOTA_BYTES:
        db.rollback()
        raise media_error("MEDIA_QUOTA_FULL")
    now = now_utc()
    item = MediaItem(
        id=generate_uuid7(),
        workspace_id=ws.id,
        status="uploading",
        kind=data["kind"],
        mime=data["mime"],
        size_bytes=data["size"],
        name=data["name"],
        tags=[],
        search_key=search_key(data["name"], []),
        storage_key=f"{MEDIA_UPLOAD_PREFIX}{ws.id}/{generate_uuid7()}",  # signed for writing; F-2
        duration_seconds=data.get("duration"),
        width=data.get("width"),
        height=data.get("height"),
        uploaded_by_user_id=member.user.id,
        uploaded_by_email=member.user.email,
        created_at=now,
    )
    db.add(item)
    db.commit()
    try:
        url, headers = s.presign_put(item.storage_key, item.mime, item.size_bytes, MEDIA_UPLOAD_LINK_SECONDS)
    except StoreFailure as exc:
        logger.warning("media upload link failed: %s", exc.kind)
        db.delete(item)
        db.commit()
        raise media_error("MEDIA_STORE_UNAVAILABLE") from None
    expires = now + timedelta(seconds=MEDIA_UPLOAD_LINK_SECONDS)
    return {"item": _payload(item), "upload": {"url": url, "headers": headers, "expiresAt": _iso(expires)}}


def _reject(db: Session, store: MediaStore, item: MediaItem, code: str, message: str | None = None) -> NoReturn:
    """Nothing is kept (AC-2): the record leaves now, the stored file now or on the next sweep."""
    item_id, key = item.id, item.storage_key
    item.status = "deleting"
    db.commit()
    _remove_object(db, store, item_id, key)
    raise media_error(code, message)


def _inspect(db: Session, store: MediaStore, key: str) -> tuple[int | None, bytes]:
    """The stored size and first bytes of `key`; a store failure answers a fixed code."""
    try:
        size = store.size(key)
        head = store.read_start(key, SNIFF_BYTES) if size else b""
    except StoreFailure as exc:
        logger.warning("media complete failed: %s", exc.kind)
        db.rollback()
        raise media_error("MEDIA_STORE_UNAVAILABLE") from None
    return size, head


def _check_file(db: Session, store: MediaStore, item: MediaItem, size: int | None, head: bytes) -> None:
    """The stored file is the declared size and type (from its content), or nothing is kept."""
    if size != item.size_bytes:
        _reject(db, store, item, "MEDIA_UPLOAD_INCOMPLETE")
    found = sniff(head)
    if found is None:
        _reject(db, store, item, "MEDIA_TYPE_UNSUPPORTED")
    if found != item.mime:
        _reject(db, store, item, "MEDIA_TYPE_MISMATCH")


@router.post("/{media_id}/complete")
def complete_upload(
    workspace_id: str,
    media_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    store: MediaStore | None = Depends(get_media_store),
):
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    s = _store(store)
    item = _find(db, ws, media_id, statuses=("uploading", "ready"), lock=True)
    if item.status == "ready":
        db.rollback()
        return {"item": _payload(item, _preview(s, item))}
    size, head = _inspect(db, s, item.storage_key)
    if size is None:
        db.rollback()
        raise media_error("MEDIA_UPLOAD_INCOMPLETE")  # the PUT has not arrived; it may still
    _check_file(db, s, item, size, head)
    # review F-2: the checked file moves to a key no link may ever write to; a PUT still made with the
    # upload link (it lives 10 minutes) lands under the upload prefix, outside the library and the
    # space, and the bucket's one-day rule removes it
    upload_key, final_key = item.storage_key, f"{ws.id}/{item.id}"
    try:
        s.copy(upload_key, final_key)
    except StoreFailure as exc:
        logger.warning("media complete copy failed: %s", exc.kind)
        db.rollback()
        raise media_error("MEDIA_STORE_UNAVAILABLE") from None
    # review round 2 L-1: the link may have written other bytes between the check and the copy, so
    # the copy itself is checked; a refusal removes the copy (tracked, swept on failure), and the
    # upload object is left to the bucket's one-day rule
    item.storage_key = final_key
    size, head = _inspect(db, s, final_key)
    _check_file(db, s, item, size, head)
    item.status = "ready"
    item.ready_at = now_utc()
    db.commit()
    try:
        s.delete(upload_key)
    except StoreFailure as exc:  # the bucket's one-day rule for the upload prefix removes it
        logger.warning("media upload object delete failed: %s", exc.kind)
    return {"item": _payload(item, _preview(s, item))}


@router.patch("/{media_id}")
def edit_media(
    workspace_id: str,
    media_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    store: MediaStore | None = Depends(get_media_store),
):
    ws, role = load_workspace(db, member, workspace_id)
    require_writer(role)
    data = validate_edit(body)
    item = _find(db, ws, media_id, lock=True)
    if "name" in data:
        item.name = data["name"]
    if "tags" in data:
        item.tags = data["tags"]
    item.search_key = search_key(item.name, list(item.tags or []))
    db.commit()
    return {"item": _payload(item, _preview(store, item))}


@router.get("/{media_id}/download")
def media_links(
    workspace_id: str,
    media_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    store: MediaStore | None = Depends(get_media_store),
):
    ws, _role = load_workspace(db, member, workspace_id)
    item = _find(db, ws, media_id)
    s = _store(store)
    try:
        args = {"filename": item.name, "content_type": item.mime}
        download = s.presign_get(item.storage_key, MEDIA_DOWNLOAD_LINK_SECONDS, inline=False, **args)
        view = s.presign_get(item.storage_key, MEDIA_DOWNLOAD_LINK_SECONDS, inline=True, **args)
    except StoreFailure as exc:
        logger.warning("media download link failed: %s", exc.kind)
        raise media_error("MEDIA_STORE_UNAVAILABLE") from None
    expires = now_utc() + timedelta(seconds=MEDIA_DOWNLOAD_LINK_SECONDS)
    return {"downloadUrl": download, "viewUrl": view, "expiresAt": _iso(expires)}


@router.delete("/{media_id}", status_code=204)
def delete_media(
    workspace_id: str,
    media_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    store: MediaStore | None = Depends(get_media_store),
):
    ws, role = load_workspace(db, member, workspace_id)
    if role != "editor":
        require_manager_role(role)
    s = _store(store)
    item = _find(db, ws, media_id, statuses=("uploading", "ready"), lock=True)
    if role == "editor" and (item.status != "uploading" or item.uploaded_by_user_id != member.user.id):
        db.rollback()  # review F-3: an editor gives back only its own unfinished upload
        require_manager_role(role)
    item_id, key = item.id, item.storage_key
    item.status = "deleting"  # gone for everyone now; no link is ever made for it again
    db.commit()
    _remove_object(db, s, item_id, key)
    return Response(status_code=204)
