"""Spec 0023 test helpers: companies with their roles, ready media written straight to the database,
and a fake Meta publish client (no real Meta, plan 0023 Constraints)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from app.clock import now_utc
from app.db import get_session_factory
from app.main import app
from app.meta_publish_client import MetaPublishFailure, get_meta_publish_client, permission_cache
from app.models import MediaItem, generate_uuid7
from tests.org_flow import active_member, create_workspace, owner_client


class Company:
    """A company (creator by default, or a local business) with owner, manager, editor and viewer."""

    def __init__(self, name: str = "Badem Kahvaltı", kind: str = "local_business", owner: TestClient | None = None) -> None:
        self.owner = owner or owner_client()
        self.ws = create_workspace(self.owner, name, kind=kind)
        self.id: str = self.ws["id"]
        tag = re.sub(r"[^a-z]", "", name.lower())[:12] or "sirket"
        self.manager, _ = active_member(self.owner, f"yonetici.{tag}@ornek.com", [(self.id, "manager")])
        self.editor, _ = active_member(self.owner, f"editor.{tag}@ornek.com", [(self.id, "editor")])
        self.viewer, _ = active_member(self.owner, f"izleyici.{tag}@ornek.com", [(self.id, "viewer")])

    def url(self, path: str = "") -> str:
        return f"/api/workspaces/{self.id}/{path}"


def media(ws: str, kind: str = "image", mime: str | None = None, size: int = 2_000_000,
          seconds: float | None = None, name: str = "menemen.jpg", status: str = "ready") -> str:
    mime = mime or ("image/jpeg" if kind == "image" else "video/mp4")
    with get_session_factory()() as db:
        item = MediaItem(
            id=generate_uuid7(), workspace_id=ws, status=status, kind=kind, mime=mime, size_bytes=size,
            name=name, tags=[], search_key=name, storage_key=f"{ws}/{generate_uuid7()}",
            duration_seconds=seconds, uploaded_by_email="sahip@ornek.com", created_at=now_utc(),
            ready_at=now_utc() if status == "ready" else None,
        )
        db.add(item)
        db.commit()
        return item.id


def draft_body(media_ids: list[str], kind: str = "post", channels: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    return {"kind": kind, "mediaIds": media_ids, "channels": ["ig"] if channels is None else channels, **extra}


class FakeMetaPublish:
    """Records every call; answers like Meta or raises the code set for that call."""

    def __init__(self) -> None:
        self.granted: frozenset[str] = frozenset(
            {"instagram_basic", "instagram_manage_insights", "pages_show_list", "pages_read_engagement",
             "instagram_content_publish", "pages_manage_posts"}
        )
        self.permissions_error: str | None = None
        self.permission_reads: list[str] = []
        self._init_ig()

    def permissions(self, token: str) -> frozenset[str]:
        self.permission_reads.append(token)
        if self.permissions_error:
            raise MetaPublishFailure(self.permissions_error)
        return self.granted

    # --- Instagram publishing (slice 2a) ---
    statuses: list[str]
    containers: list[dict[str, str]]
    published: list[str]
    tokens: list[str]

    def _init_ig(self) -> None:
        self.statuses = ["FINISHED"]
        self.containers = []
        self.published = []
        self.tokens = []
        self.container_error: str | None = None
        self.status_error: str | None = None
        self.publish_error: str | None = None
        self.during_container: Any = None
        self.during_publish: Any = None
        self.permalink = "https://www.instagram.com/p/ABC123/"
        self.status_reads = 0

    def ig_container(self, token: str, ig_user_id: str, params: dict[str, str]) -> str:
        self.tokens.append(token)
        if self.during_container:
            hook, self.during_container = self.during_container, None
            hook()
        if self.container_error:
            raise MetaPublishFailure(self.container_error)
        self.containers.append({"ig": ig_user_id, **params})
        return f"cont{len(self.containers)}"

    def ig_status(self, token: str, container_id: str) -> str:
        self.status_reads += 1
        if self.status_error:
            raise MetaPublishFailure(self.status_error)
        return self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]

    def ig_publish(self, token: str, ig_user_id: str, container_id: str, timeout: float) -> str:
        if self.during_publish:
            hook, self.during_publish = self.during_publish, None
            hook()
        if self.publish_error:
            raise MetaPublishFailure(self.publish_error)
        self.published.append(container_id)
        return f"media{len(self.published)}"

    def ig_permalink(self, token: str, media_id: str) -> str | None:
        return self.permalink


@contextmanager
def fake_meta_publish() -> Iterator[FakeMetaPublish]:
    fake = FakeMetaPublish()
    permission_cache.clear()
    app.dependency_overrides[get_meta_publish_client] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.pop(get_meta_publish_client, None)
        permission_cache.clear()
