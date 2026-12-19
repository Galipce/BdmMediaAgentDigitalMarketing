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
        self._init_fb()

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
        self.during_status: Any = None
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
        if self.during_status:
            hook, self.during_status = self.during_status, None
            hook()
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

    # --- Facebook page publishing (slice 2b) ---
    def _init_fb(self) -> None:
        self.page_tokens_used: list[str] = []
        self.fb_calls: list[tuple[str, dict[str, Any]]] = []
        self.page_token_error: str | None = None
        self.fb_publish_error: str | None = None
        self.fb_video_statuses = ["FINISHED"]
        self.fb_link = "https://www.facebook.com/bademkahvalti/posts/1"

    def page_token(self, token: str, page_id: str) -> str:
        if self.page_token_error:
            raise MetaPublishFailure(self.page_token_error)
        self.tokens.append(token)
        return "PAGE-TOKEN-GIZLI-0023"

    def _fb(self, name: str, page_token: str, publishing: bool = False, **kw: Any) -> None:
        self.page_tokens_used.append(page_token)
        self.fb_calls.append((name, kw))
        if publishing and self.fb_publish_error:
            raise MetaPublishFailure(self.fb_publish_error)

    def fb_photo(self, page_token: str, page_id: str, url: str, caption: str, *, published: bool, timeout: float) -> str:
        self._fb("photo", page_token, publishing=published, page=page_id, url=url, caption=caption, published=published)
        return f"{'post' if published else 'photo'}{len(self.fb_calls)}"

    def fb_feed(self, page_token: str, page_id: str, message: str, photo_ids: list[str], timeout: float) -> str:
        self._fb("feed", page_token, publishing=True, message=message, photos=photo_ids)
        return "feedpost1"

    def fb_video_start(self, page_token: str, page_id: str, edge: str) -> str:
        self._fb("video_start", page_token, edge=edge)
        return "vid1"

    def fb_video_upload(self, page_token: str, video_id: str, file_url: str) -> None:
        self._fb("video_upload", page_token, video=video_id, file_url=file_url)

    def fb_video_status(self, page_token: str, video_id: str) -> str:
        self._fb("video_status", page_token, video=video_id)
        return self.fb_video_statuses.pop(0) if len(self.fb_video_statuses) > 1 else self.fb_video_statuses[0]

    def fb_video_finish(self, page_token: str, page_id: str, edge: str, video_id: str, description: str, timeout: float) -> str:
        self._fb("video_finish", page_token, publishing=True, edge=edge, video=video_id, description=description)
        return "videopost1"

    def fb_photo_story(self, page_token: str, page_id: str, photo_id: str, timeout: float) -> str:
        self._fb("photo_story", page_token, publishing=True, photo=photo_id)
        return "storypost1"

    def fb_permalink(self, page_token: str, post_id: str) -> str | None:
        return self.fb_link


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
