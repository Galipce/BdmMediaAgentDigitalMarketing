"""Spec 0021 G-1: /health shows the running release from APP_VERSION; anything else is the default."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize(
    "value,shown",
    [("3f2a9c1", "3f2a9c1"), ("branch-feature_0020.x", "branch-feature_0020.x"), ("", "0.1.0"), ("<b>x</b>", "0.1.0"), ("a" * 65, "0.1.0")],
)
def test_health_shows_the_release(monkeypatch: pytest.MonkeyPatch, value: str, shown: str):
    monkeypatch.setenv("APP_VERSION", value)
    body = TestClient(app).get("/health").json()
    assert body == {"status": "ok", "service": "bdm-media-api", "version": shown}
