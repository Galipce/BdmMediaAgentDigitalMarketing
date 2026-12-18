"""Spec 0013 / ADR 0004: the call from services/api to services/ai-engine for one draft.

Only `outreach_rules.model_input` builds the payload (R-3). Every failure becomes a fixed reason code;
no text from the other side and no part of the payload reaches a log or a response (R-10).
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from .config import AI_ENGINE_TIMEOUT_SECONDS, get_ai_engine_token, get_ai_engine_url

AI_CODES = ("AI_TIMEOUT", "AI_UNAVAILABLE", "AI_REFUSED", "AI_BAD_OUTPUT")


class AIFailure(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AIClient(Protocol):
    def draft(self, payload: dict[str, Any]) -> dict[str, str]: ...


class HttpAIClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def draft(self, payload: dict[str, Any]) -> dict[str, str]:
        url, token = get_ai_engine_url(), get_ai_engine_token()
        if url is None or token is None:
            raise AIFailure("AI_UNAVAILABLE")
        try:
            with httpx.Client(timeout=AI_ENGINE_TIMEOUT_SECONDS, transport=self.transport) as client:
                resp = client.post(
                    f"{url}/internal/v1/outreach/draft", json=payload, headers={"X-Internal-Token": token}
                )
        except httpx.TimeoutException:
            raise AIFailure("AI_TIMEOUT") from None
        except httpx.HTTPError:
            raise AIFailure("AI_UNAVAILABLE") from None
        try:
            data = resp.json()
        except ValueError:
            raise AIFailure("AI_UNAVAILABLE") from None
        if resp.status_code != 200:
            code = data.get("error", {}).get("code") if isinstance(data, dict) else None
            raise AIFailure(code if code in AI_CODES else "AI_UNAVAILABLE")
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("subject"), str)
            or not isinstance(data.get("body"), str)
        ):
            raise AIFailure("AI_BAD_OUTPUT")
        return {"subject": data["subject"], "body": data["body"]}


def get_ai_client() -> AIClient:
    """FastAPI dependency; tests override it with a fake, so no test calls ai-engine."""
    return HttpAIClient()


# --- Spec 0018 / ADR 0009: the creator analysis --------------------------------------------------


class CreatorAIClient(Protocol):
    def analyze(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]: ...


class HttpCreatorAIClient:
    """`creator_rules.model_input` is the only payload; the answer is checked by `creator_rules.model_text`.
    No payload or answer text reaches a log or an exception message."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def analyze(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        url, token = get_ai_engine_url(), get_ai_engine_token()
        if url is None or token is None:
            raise AIFailure("AI_UNAVAILABLE")
        try:
            with httpx.Client(timeout=max(1.0, timeout), transport=self.transport) as client:
                resp = client.post(
                    f"{url}/internal/v1/creator/analysis", json=payload, headers={"X-Internal-Token": token}
                )
        except httpx.TimeoutException:
            raise AIFailure("AI_TIMEOUT") from None
        except httpx.HTTPError:
            raise AIFailure("AI_UNAVAILABLE") from None
        try:
            data = resp.json()
        except ValueError:
            raise AIFailure("AI_UNAVAILABLE") from None
        if resp.status_code != 200:
            code = data.get("error", {}).get("code") if isinstance(data, dict) else None
            raise AIFailure(code if code in AI_CODES else "AI_UNAVAILABLE")
        if not isinstance(data, dict):
            raise AIFailure("AI_BAD_OUTPUT")
        return data


def get_creator_ai_client() -> CreatorAIClient:
    """FastAPI dependency; tests override it with a fake, so no test calls ai-engine."""
    return HttpCreatorAIClient()


# --- Spec 0019: the collaboration proposal ---------------------------------------------------------


class ProposalAIClient(Protocol):
    def propose(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]: ...


class HttpProposalAIClient:
    """`proposal_rules.model_input` is the only payload; the answer is checked by
    `proposal_rules.model_output`. No payload or answer text reaches a log or an exception message."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def propose(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        url, token = get_ai_engine_url(), get_ai_engine_token()
        if url is None or token is None:
            raise AIFailure("AI_UNAVAILABLE")
        try:
            with httpx.Client(timeout=max(1.0, timeout), transport=self.transport) as client:
                resp = client.post(
                    f"{url}/internal/v1/creator/proposal", json=payload, headers={"X-Internal-Token": token}
                )
        except httpx.TimeoutException:
            raise AIFailure("AI_TIMEOUT") from None
        except httpx.HTTPError:
            raise AIFailure("AI_UNAVAILABLE") from None
        try:
            data = resp.json()
        except ValueError:
            raise AIFailure("AI_UNAVAILABLE") from None
        if resp.status_code != 200:
            code = data.get("error", {}).get("code") if isinstance(data, dict) else None
            raise AIFailure(code if code in AI_CODES else "AI_UNAVAILABLE")
        if not isinstance(data, dict):
            raise AIFailure("AI_BAD_OUTPUT")
        return data


class DiscoveryAIClient(Protocol):
    def discover(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]: ...


class HttpDiscoveryAIClient:
    """Spec 0020: `discovery_rules.model_input` is the only payload; the answer is checked by
    `discovery_rules.model_output`. No payload or answer text reaches a log or an exception message."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def discover(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        url, token = get_ai_engine_url(), get_ai_engine_token()
        if url is None or token is None:
            raise AIFailure("AI_UNAVAILABLE")
        try:
            with httpx.Client(timeout=max(1.0, timeout), transport=self.transport) as client:
                resp = client.post(
                    f"{url}/internal/v1/creator/discovery", json=payload, headers={"X-Internal-Token": token}
                )
        except httpx.TimeoutException:
            raise AIFailure("AI_TIMEOUT") from None
        except httpx.HTTPError:
            raise AIFailure("AI_UNAVAILABLE") from None
        try:
            data = resp.json()
        except ValueError:
            raise AIFailure("AI_UNAVAILABLE") from None
        if resp.status_code != 200:
            code = data.get("error", {}).get("code") if isinstance(data, dict) else None
            raise AIFailure(code if code in AI_CODES else "AI_UNAVAILABLE")
        if not isinstance(data, dict):
            raise AIFailure("AI_BAD_OUTPUT")
        return data


def get_discovery_ai_client() -> DiscoveryAIClient:
    """FastAPI dependency; tests override it with a fake, so no test calls ai-engine."""
    return HttpDiscoveryAIClient()


def get_proposal_ai_client() -> ProposalAIClient:
    """FastAPI dependency; tests override it with a fake, so no test calls ai-engine."""
    return HttpProposalAIClient()


# --- Spec 0023: the caption of a company's post ------------------------------------------------------


class ContentAIClient(Protocol):
    def caption(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]: ...


class HttpContentAIClient:
    """The payload is exactly `services/contracts/content-caption-request.json`'s fields; no payload, picture
    or answer text reaches a log or an exception message."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def caption(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        url, token = get_ai_engine_url(), get_ai_engine_token()
        if url is None or token is None:
            raise AIFailure("AI_UNAVAILABLE")
        try:
            with httpx.Client(timeout=max(1.0, timeout), transport=self.transport) as client:
                resp = client.post(f"{url}/internal/v1/content/caption", json=payload, headers={"X-Internal-Token": token})
        except httpx.TimeoutException:
            raise AIFailure("AI_TIMEOUT") from None
        except httpx.HTTPError:
            raise AIFailure("AI_UNAVAILABLE") from None
        try:
            data = resp.json()
        except ValueError:
            raise AIFailure("AI_UNAVAILABLE") from None
        if resp.status_code != 200:
            code = data.get("error", {}).get("code") if isinstance(data, dict) else None
            raise AIFailure(code if code in AI_CODES else "AI_UNAVAILABLE")
        if not isinstance(data, dict):
            raise AIFailure("AI_BAD_OUTPUT")
        return data


def get_content_ai_client() -> ContentAIClient:
    """FastAPI dependency; tests override it with a fake, so no test calls ai-engine."""
    return HttpContentAIClient()
