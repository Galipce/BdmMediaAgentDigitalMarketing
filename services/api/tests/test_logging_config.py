"""Spec 0022 VERIFY round 2 (S-2): the panel's own outcome lines reach stdout in production, and the
HTTP client loggers (Instagram's token and app secret travel in their URLs) stay below INFO."""

import io
import logging

import app.main  # noqa: F401  (configures the loggers on import, like the server)


def _handler() -> logging.StreamHandler:
    found = [h for h in logging.getLogger("bdm").handlers if h.get_name() == "bdm-stdout"]
    assert len(found) == 1  # exactly one, however often the module is imported
    assert isinstance(found[0], logging.StreamHandler)
    return found[0]


def test_bdm_outcome_line_is_written():
    handler = _handler()
    buffer = io.StringIO()
    old = handler.setStream(buffer)
    try:
        logging.getLogger("bdm.api.instagram").info("instagram connect outcome=ok extra_permissions=%s", "email")
    finally:
        handler.setStream(old)
    assert "INFO bdm.api.instagram: instagram connect outcome=ok extra_permissions=email" in buffer.getvalue()


def test_http_client_loggers_stay_quiet():
    for name in ("httpx", "httpcore"):
        assert not logging.getLogger(name).isEnabledFor(logging.INFO)
