"""Spec 0017 / ADR 0008: the media store (an S3-compatible object store).

Only signed links leave the API: an upload is a 10-minute PUT signed for one key, one size and one
type; a download or a preview is a 5-minute GET. Review F-2: an upload key lives under `uploads/`
only until `complete` copies the checked file to its own key, one never signed for writing. The store's keys and endpoint never reach a log, a
response or an exception message: every failure becomes `StoreFailure` carrying only the error's type
name, and nothing from boto is chained (`from None`).
"""

from __future__ import annotations

import re
from typing import Any, Protocol
from urllib.parse import quote

from .config import MEDIA_STORE_COPY_TIMEOUT_SECONDS, MEDIA_STORE_TIMEOUT_SECONDS, MediaS3, get_media_s3


class StoreFailure(Exception):
    """The store could not be reached or refused. `kind` is an exception type name, never a message."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


class MediaStore(Protocol):
    def presign_put(self, key: str, content_type: str, size: int, expires: int) -> tuple[str, dict[str, str]]: ...
    def presign_get(self, key: str, expires: int, *, filename: str, content_type: str, inline: bool) -> str: ...
    def size(self, key: str) -> int | None: ...
    def read_start(self, key: str, length: int) -> bytes: ...
    def copy(self, source: str, target: str) -> None: ...
    def delete(self, key: str) -> None: ...


_UNSAFE = re.compile(r'[^A-Za-z0-9._ -]')


def content_disposition(filename: str, inline: bool) -> str:
    """RFC 6266: an ASCII fallback and the UTF-8 name; no quote or line break can break out."""
    fallback = _UNSAFE.sub("_", filename)[:120] or "dosya"
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


class S3MediaStore:
    def __init__(self, conf: MediaS3) -> None:
        import boto3  # type: ignore[import-untyped]
        from botocore.config import Config  # type: ignore[import-untyped]

        self.bucket = conf.bucket

        def client(read_timeout: float) -> Any:
            return boto3.client(
                "s3",
                endpoint_url=conf.endpoint,
                aws_access_key_id=conf.access_key_id,
                aws_secret_access_key=conf.secret_access_key,
                region_name=conf.region,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    connect_timeout=MEDIA_STORE_TIMEOUT_SECONDS,
                    read_timeout=read_timeout,
                    retries={"max_attempts": 2},
                ),
            )

        self.client: Any = client(MEDIA_STORE_TIMEOUT_SECONDS)
        self.copier: Any = client(MEDIA_STORE_COPY_TIMEOUT_SECONDS)

    def _call(self, name: str, **kwargs: Any) -> Any:
        try:
            return getattr(self.client, name)(Bucket=self.bucket, **kwargs)
        except Exception as exc:  # noqa: BLE001 — boto messages may name the endpoint; type name only
            raise StoreFailure(type(exc).__name__) from None

    def presign_put(self, key: str, content_type: str, size: int, expires: int) -> tuple[str, dict[str, str]]:
        try:
            url = self.client.generate_presigned_url(
                "put_object",
                Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type, "ContentLength": size},
                ExpiresIn=expires,
                HttpMethod="PUT",
            )
        except Exception as exc:  # noqa: BLE001 — boto messages may name the endpoint; type name only
            raise StoreFailure(type(exc).__name__) from None
        return url, {"Content-Type": content_type}

    def presign_get(self, key: str, expires: int, *, filename: str, content_type: str, inline: bool) -> str:
        try:
            return str(
                self.client.generate_presigned_url(
                    "get_object",
                    Params={
                        "Bucket": self.bucket,
                        "Key": key,
                        "ResponseContentType": content_type,
                        "ResponseContentDisposition": content_disposition(filename, inline),
                    },
                    ExpiresIn=expires,
                )
            )
        except Exception as exc:  # noqa: BLE001 — boto messages may name the endpoint; type name only
            raise StoreFailure(type(exc).__name__) from None

    def size(self, key: str) -> int | None:
        try:
            head = self.client.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:  # noqa: BLE001 — boto messages may name the endpoint; type name only
            code = getattr(exc, "response", {}).get("Error", {}).get("Code") if hasattr(exc, "response") else None
            if code in ("404", "NoSuchKey", "NotFound"):
                return None
            raise StoreFailure(type(exc).__name__) from None
        return int(head["ContentLength"])

    def read_start(self, key: str, length: int) -> bytes:
        resp = self._call("get_object", Key=key, Range=f"bytes=0-{length - 1}")
        try:
            return bytes(resp["Body"].read(length))
        except Exception as exc:  # noqa: BLE001 — boto messages may name the endpoint; type name only
            raise StoreFailure(type(exc).__name__) from None

    def copy(self, source: str, target: str) -> None:
        """Inside the store (no bytes through the API); type and length come with the object."""
        try:
            self.copier.copy_object(Bucket=self.bucket, Key=target, CopySource={"Bucket": self.bucket, "Key": source})
        except Exception as exc:  # noqa: BLE001 — boto messages may name the endpoint; type name only
            raise StoreFailure(type(exc).__name__) from None

    def delete(self, key: str) -> None:
        self._call("delete_object", Key=key)


def get_media_store() -> MediaStore | None:
    """FastAPI dependency; tests override it with a fake, so no test reaches a real store."""
    conf = get_media_s3()
    return S3MediaStore(conf) if conf is not None else None
