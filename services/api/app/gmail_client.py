"""Spec 0014 / ADR 0005: the calls from services/api to Google for the company's Gmail account.

Six calls: exchange the consent code, renew a short-lived access token, send one message (spec 0017:
into a thread), read the headers of one thread (spec 0016), read one thread in full for a reply draft
(spec 0017, ADR 0007), withdraw the permission. A full thread's text is returned to the caller only;
it is never logged here. Every failure becomes a fixed reason code; no token, client secret, Google error
body or message text reaches a log, a response or an exception message (R-7, R-9, AC-10).

Only the send call can end with an unknown result: a timeout after the request may have reached
Google (read/write timeout) is GMAIL_SEND_UNKNOWN; a refused connection is certain (GMAIL_NETWORK).
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from .config import (
    GMAIL_METADATA_SCOPE,
    GMAIL_READONLY_SCOPE,
    GMAIL_SCOPES,
    GMAIL_SEND_SCOPE,
    GMAIL_TIMEOUT_SECONDS,
    get_google_oauth,
)
from .reply_text import html_to_text

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
THREAD_URL = "https://gmail.googleapis.com/gmail/v1/users/me/threads/"
SEND_SCOPE = GMAIL_SEND_SCOPE
# R-3: the only headers asked for; the subject, names in other headers and the body are never requested
REPLY_HEADERS = ("From", "Auto-Submitted", "X-Autoreply", "Precedence", "Content-Type")
# review round 1 M-2: a partial answer — no snippet (a piece of the body) ever comes back
THREAD_FIELDS = "messages(labelIds,internalDate,payload/headers)"
# spec 0017: the full thread for a reply draft; still no snippet
FULL_FIELDS = "messages(labelIds,internalDate,payload)"
FULL_HEADERS = (*REPLY_HEADERS, "Message-ID")
# the most text one message may hand over before cleaning (the model gets at most 5000 characters)
TEXT_READ_MAX = 30_000  # review round 1 F-1: = reply_text.INPUT_MAX; nothing beyond it is ever looked at
# review round 1 L-1: Google's reasons for a missing permission; any other 403 is a plain refusal
PERMISSION_REASONS = {"insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}


class GmailFailure(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Grant:
    refresh_token: str
    address: str
    # spec 0016 R-7, G-5: Google also granted header reading (the user may untick it)
    read_granted: bool = False
    # spec 0017 R-12: Google granted gmail.readonly, so a reply's text may be read
    text_read_granted: bool = False


@dataclass
class ThreadMessage:
    """One message of a thread, as far as spec 0016 needs it: its labels, the time Gmail received it
    and the few headers in REPLY_HEADERS (names as Gmail gives them)."""

    labels: list[str]
    received_ms: int
    headers: dict[str, str]


@dataclass
class FullMessage(ThreadMessage):
    """Spec 0017: a message with its plain text (the text/plain part, else the HTML part as text; no
    attachment is ever read). Held in memory for one request only (ADR 0007)."""

    text: str = ""


class GmailClient(Protocol):
    def authorization_url(self, state: str, code_challenge: str) -> str: ...
    def exchange_code(self, code: str, code_verifier: str) -> Grant: ...
    def access_token(self, refresh_token: str) -> str: ...
    def send(self, access_token: str, raw_message: bytes, thread_id: str | None = None) -> str | None: ...
    def thread_headers(self, access_token: str, thread_id: str, timeout: float | None = None) -> list[ThreadMessage]: ...
    def thread_full(self, access_token: str, thread_id: str, timeout: float | None = None) -> list[FullMessage]: ...
    def revoke(self, token: str) -> bool: ...


def _id_token_email(id_token: Any, client_id: str) -> str | None:
    """The account's address from the id_token Google returned on this direct TLS call (OIDC allows
    skipping the signature check for a token received from the token endpoint itself)."""
    if not isinstance(id_token, str) or id_token.count(".") != 2:
        return None
    part = id_token.split(".")[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (binascii.Error, ValueError):
        return None
    if not isinstance(claims, dict) or claims.get("aud") != client_id or claims.get("email_verified") is not True:
        return None
    email = claims.get("email")
    return email.strip().lower() if isinstance(email, str) and "@" in email else None


class HttpGmailClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=GMAIL_TIMEOUT_SECONDS, transport=self.transport)

    def _oauth(self):
        oauth = get_google_oauth()
        if oauth is None:
            raise GmailFailure("GMAIL_UNAVAILABLE")
        return oauth

    def authorization_url(self, state: str, code_challenge: str) -> str:
        oauth = self._oauth()
        query = urlencode(
            {
                "client_id": oauth.client_id,
                "redirect_uri": oauth.redirect_uri,
                "response_type": "code",
                "scope": " ".join(GMAIL_SCOPES),
                "access_type": "offline",
                "prompt": "consent",
                "include_granted_scopes": "false",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"{AUTH_URL}?{query}"

    def _token_call(self, form: dict[str, str]) -> dict[str, Any]:
        try:
            with self._client() as client:
                resp = client.post(TOKEN_URL, data=form)
        except httpx.HTTPError:
            raise GmailFailure("GMAIL_NETWORK") from None
        try:
            data = resp.json()
        except ValueError:
            raise GmailFailure("GMAIL_REJECTED") from None
        if not isinstance(data, dict):
            raise GmailFailure("GMAIL_REJECTED")
        if resp.status_code != 200:
            # invalid_grant: revoked, password changed, testing-mode expiry (R-3)
            raise GmailFailure("GMAIL_BROKEN" if data.get("error") == "invalid_grant" else "GMAIL_REJECTED")
        return data

    def exchange_code(self, code: str, code_verifier: str) -> Grant:
        oauth = self._oauth()
        data = self._token_call(
            {
                "code": code,
                "client_id": oauth.client_id,
                "client_secret": oauth.client_secret,
                "redirect_uri": oauth.redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            }
        )
        refresh = data.get("refresh_token")
        scopes = str(data.get("scope", "")).split()
        address = _id_token_email(data.get("id_token"), oauth.client_id)
        if not isinstance(refresh, str) or not refresh or SEND_SCOPE not in scopes or address is None:
            raise GmailFailure("GMAIL_REJECTED")
        return Grant(
            refresh_token=refresh,
            address=address,
            read_granted=GMAIL_METADATA_SCOPE in scopes or GMAIL_READONLY_SCOPE in scopes,
            text_read_granted=GMAIL_READONLY_SCOPE in scopes,
        )

    def access_token(self, refresh_token: str) -> str:
        oauth = self._oauth()
        data = self._token_call(
            {
                "refresh_token": refresh_token,
                "client_id": oauth.client_id,
                "client_secret": oauth.client_secret,
                "grant_type": "refresh_token",
            }
        )
        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            raise GmailFailure("GMAIL_REJECTED")
        return token

    def send(self, access_token: str, raw_message: bytes, thread_id: str | None = None) -> str | None:
        """Sends; returns the Gmail thread id of the sent message (spec 0016), or None if Google's
        answer did not carry one (the message is sent either way). Spec 0017: `thread_id` puts a reply
        into the conversation it answers (with matching In-Reply-To / References and subject)."""
        body = {"raw": base64.urlsafe_b64encode(raw_message).decode("ascii")}
        if thread_id is not None:
            body["threadId"] = _safe_id(thread_id)
        try:
            with self._client() as client:
                resp = client.post(SEND_URL, json=body, headers={"Authorization": f"Bearer {access_token}"})
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise GmailFailure("GMAIL_NETWORK") from None  # never reached Google
        except httpx.TimeoutException:
            raise GmailFailure("GMAIL_SEND_UNKNOWN") from None  # may have been sent (R-7a)
        except httpx.HTTPError:
            raise GmailFailure("GMAIL_SEND_UNKNOWN") from None  # the connection broke mid-request
        if 200 <= resp.status_code < 300:
            return _thread_id(resp)
        if resp.status_code == 401:
            raise GmailFailure("GMAIL_BROKEN")
        if resp.status_code == 429 or (resp.status_code == 403 and _rate_limited(resp)):
            raise GmailFailure("GMAIL_LIMIT")
        if resp.status_code >= 500:
            raise GmailFailure("GMAIL_SEND_UNKNOWN")  # Google's own failure: it may or may not have gone
        raise GmailFailure("GMAIL_REJECTED")

    def thread_headers(self, access_token: str, thread_id: str, timeout: float | None = None) -> list[ThreadMessage]:
        """ADR 0006: `threads.get` with `format=metadata`, only REPLY_HEADERS and only THREAD_FIELDS.
        404 (the thread was deleted) is GMAIL_THREAD_GONE; a 403 that says the permission is missing is
        GMAIL_READ_NOT_GRANTED, any other 403 GMAIL_REJECTED."""
        params = httpx.QueryParams(
            {"format": "metadata", "metadataHeaders": list(REPLY_HEADERS), "fields": THREAD_FIELDS}
        )
        messages = self._thread(access_token, thread_id, params, timeout)
        return [m for m in (_thread_message(x) for x in messages) if m is not None]

    def thread_full(self, access_token: str, thread_id: str, timeout: float | None = None) -> list[FullMessage]:
        """ADR 0007: `threads.get` with `format=full` (gmail.readonly), only FULL_FIELDS; the same
        failure codes as thread_headers. Attachments are never fetched."""
        params = httpx.QueryParams({"format": "full", "fields": FULL_FIELDS})
        messages = self._thread(access_token, thread_id, params, timeout)
        out: list[FullMessage] = []
        for raw in messages:
            base = _thread_message(raw, FULL_HEADERS)
            if base is not None:
                payload = raw.get("payload") if isinstance(raw, dict) else None
                out.append(FullMessage(base.labels, base.received_ms, base.headers, _message_text(payload)))
        return out

    def _thread(self, access_token: str, thread_id: str, params: httpx.QueryParams, timeout: float | None) -> list[Any]:
        limit = GMAIL_TIMEOUT_SECONDS if timeout is None else max(0.1, min(timeout, GMAIL_TIMEOUT_SECONDS))
        try:
            with httpx.Client(timeout=limit, transport=self.transport) as client:
                resp = client.get(
                    THREAD_URL + _safe_id(thread_id), params=params, headers={"Authorization": f"Bearer {access_token}"}
                )
        except httpx.HTTPError:
            raise GmailFailure("GMAIL_NETWORK") from None
        if resp.status_code == 404:
            raise GmailFailure("GMAIL_THREAD_GONE")
        if resp.status_code == 401:
            raise GmailFailure("GMAIL_BROKEN")
        if resp.status_code == 429 or (resp.status_code == 403 and _rate_limited(resp)):
            raise GmailFailure("GMAIL_LIMIT")
        if resp.status_code == 403 and _reasons(resp) & PERMISSION_REASONS:
            raise GmailFailure("GMAIL_READ_NOT_GRANTED")
        if resp.status_code != 200:
            raise GmailFailure("GMAIL_REJECTED")
        try:
            data = resp.json()
        except ValueError:
            raise GmailFailure("GMAIL_REJECTED") from None
        messages = data.get("messages") if isinstance(data, dict) else None
        if not isinstance(messages, list):
            raise GmailFailure("GMAIL_REJECTED")
        return messages

    def revoke(self, token: str) -> bool:
        try:
            with self._client() as client:
                resp = client.post(REVOKE_URL, data={"token": token})  # in the body, never in the URL
        except httpx.HTTPError:
            return False
        return resp.status_code == 200


def _reasons(resp: httpx.Response) -> set[str]:
    """Google's error reasons, from both answer shapes (`errors[].reason`, `details[].reason`)."""
    try:
        data = resp.json()
    except ValueError:
        return set()
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict):
        return set()
    items = [*(error.get("errors") or []), *(error.get("details") or [])]
    return {e["reason"] for e in items if isinstance(e, dict) and isinstance(e.get("reason"), str)}


def _rate_limited(resp: httpx.Response) -> bool:
    return bool(_reasons(resp) & {"rateLimitExceeded", "userRateLimitExceeded", "dailyLimitExceeded"})


def _safe_id(thread_id: str) -> str:
    """A Gmail id is hex; anything else never reaches the URL path."""
    if not thread_id or len(thread_id) > 64 or not all(c in "0123456789abcdefABCDEF" for c in thread_id):
        raise GmailFailure("GMAIL_THREAD_GONE")
    return thread_id


def _thread_id(resp: httpx.Response) -> str | None:
    try:
        data = resp.json()
    except ValueError:
        return None
    tid = data.get("threadId") if isinstance(data, dict) else None
    try:
        return _safe_id(tid) if isinstance(tid, str) else None
    except GmailFailure:
        return None


def _thread_message(raw: Any, wanted: tuple[str, ...] = REPLY_HEADERS) -> ThreadMessage | None:
    if not isinstance(raw, dict):
        return None
    labels = [x for x in raw.get("labelIds", []) if isinstance(x, str)] if isinstance(raw.get("labelIds"), list) else []
    try:
        received = int(raw.get("internalDate", ""))
    except (TypeError, ValueError):
        return None
    headers: dict[str, str] = {}
    payload = raw.get("payload")
    for h in payload.get("headers", []) if isinstance(payload, dict) else []:
        if isinstance(h, dict) and isinstance(h.get("name"), str) and isinstance(h.get("value"), str):
            name = next((n for n in wanted if n.lower() == h["name"].lower()), None)
            if name is not None:
                headers[name] = h["value"]  # only the asked-for headers are kept, whatever Google sends
    return ThreadMessage(labels=labels, received_ms=received, headers=headers)


def _part_data(part: dict[str, Any]) -> str | None:
    """A part's own text (inline `body.data`); a part that is an attachment is never read."""
    if part.get("filename") or not isinstance(part.get("body"), dict):
        return None
    data = part["body"].get("data")
    if not isinstance(data, str):
        return None
    try:
        raw = base64.urlsafe_b64decode(data[: TEXT_READ_MAX * 2] + "=" * (-len(data) % 4))
    except (binascii.Error, ValueError):
        return None
    return raw.decode("utf-8", errors="replace")[:TEXT_READ_MAX]


def _walk(part: Any, depth: int = 0) -> list[dict[str, Any]]:
    if not isinstance(part, dict) or depth > 8:
        return []
    out = [part]
    for child in part.get("parts") or []:
        out.extend(_walk(child, depth + 1))
    return out


def _message_text(payload: Any) -> str:
    """G-4: the text/plain part; else the text/html part with its tags removed; else nothing."""
    parts = _walk(payload)
    for mime, convert in (("text/plain", False), ("text/html", True)):
        for part in parts:
            if str(part.get("mimeType", "")).lower() == mime:
                text = _part_data(part)
                if text:
                    return html_to_text(text) if convert else text
    return ""


def get_gmail_client() -> GmailClient:
    """FastAPI dependency; tests override it with a fake, so no test calls Google."""
    return HttpGmailClient()
