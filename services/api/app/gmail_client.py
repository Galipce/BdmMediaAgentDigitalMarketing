"""Spec 0014 / ADR 0005: the calls from services/api to Google for the company's Gmail account.

Four calls: exchange the consent code, renew a short-lived access token, send one message, withdraw
the permission. Every failure becomes a fixed reason code; no token, client secret, Google error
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

from .config import GMAIL_SCOPES, GMAIL_TIMEOUT_SECONDS, get_google_oauth

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"


class GmailFailure(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Grant:
    refresh_token: str
    address: str


class GmailClient(Protocol):
    def authorization_url(self, state: str, code_challenge: str) -> str: ...
    def exchange_code(self, code: str, code_verifier: str) -> Grant: ...
    def access_token(self, refresh_token: str) -> str: ...
    def send(self, access_token: str, raw_message: bytes) -> None: ...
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
        return Grant(refresh_token=refresh, address=address)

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

    def send(self, access_token: str, raw_message: bytes) -> None:
        body = {"raw": base64.urlsafe_b64encode(raw_message).decode("ascii")}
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
            return
        if resp.status_code == 401:
            raise GmailFailure("GMAIL_BROKEN")
        if resp.status_code == 429 or (resp.status_code == 403 and _rate_limited(resp)):
            raise GmailFailure("GMAIL_LIMIT")
        if resp.status_code >= 500:
            raise GmailFailure("GMAIL_SEND_UNKNOWN")  # Google's own failure: it may or may not have gone
        raise GmailFailure("GMAIL_REJECTED")

    def revoke(self, token: str) -> bool:
        try:
            with self._client() as client:
                resp = client.post(REVOKE_URL, data={"token": token})  # in the body, never in the URL
        except httpx.HTTPError:
            return False
        return resp.status_code == 200


def _rate_limited(resp: httpx.Response) -> bool:
    try:
        data = resp.json()
    except ValueError:
        return False
    errors = data.get("error", {}).get("errors", []) if isinstance(data, dict) else []
    reasons = {e.get("reason") for e in errors if isinstance(e, dict)}
    return bool(reasons & {"rateLimitExceeded", "userRateLimitExceeded", "dailyLimitExceeded"})


def get_gmail_client() -> GmailClient:
    """FastAPI dependency; tests override it with a fake, so no test calls Google."""
    return HttpGmailClient()
