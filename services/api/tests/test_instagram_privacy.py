"""Spec 0018: the Instagram token and the account's data stay out of responses, logs and the database
(AC-3, AC-7). The analysis half is in step 6 of the plan."""

import logging

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import InstagramConnection
from tests.instagram_flow import APP_SECRET, LONG_TOKEN, connect, fake_instagram, ig_url
from tests.outreach_flow import Setup

SECRETS = (LONG_TOKEN, APP_SECRET)


def _all_text(db: Session) -> str:
    """Every text and binary value of the 0018 tables, as one string (bytes decoded leniently)."""
    out = []
    for table in ("instagram_connections", "creator_analyses", "oauth_states"):
        for row in db.execute(text(f"SELECT * FROM {table}")).all():  # fixed table names only
            for value in row:
                out.append(bytes(value).decode("latin-1") if isinstance(value, bytes | memoryview) else str(value))
    return "\n".join(out)


def test_token_encrypted_and_never_in_responses_or_logs(api_client: TestClient, db_session: Session, fixed_now, caplog):
    caplog.set_level(logging.DEBUG)
    with fake_instagram():
        s = Setup()
        back = connect(s.manager, s.ws["id"])
        responses = [back.text]
        for c in (s.owner, s.manager, s.editor, s.viewer):
            responses.append(c.get(ig_url(s.ws["id"])).text)
        row = db_session.query(InstagramConnection).one()
        assert row.key_id == "k1"
        assert LONG_TOKEN.encode() not in bytes(row.token_enc)
        stored = _all_text(db_session)
        responses.append(s.manager.delete(ig_url(s.ws["id"])).text)
        for secret in SECRETS:
            assert secret not in stored
            for body in responses:
                assert secret not in body
            assert secret not in caplog.text
        # only outcomes are logged
        assert "instagram connect outcome=ok" in caplog.text


def test_failed_connect_logs_no_meta_text(api_client: TestClient, db_session: Session, fixed_now, caplog):
    caplog.set_level(logging.DEBUG)
    with fake_instagram() as ig:
        s = Setup()
        ig.exchange_error = "INSTAGRAM_REJECTED"
        back = connect(s.manager, s.ws["id"], error_description="Gizli Meta aciklamasi")
        assert "instagram=failed" in back.text
        back = connect(s.manager, s.ws["id"], code="", error="access_denied", error_description="Gizli Meta aciklamasi")
        assert "instagram=denied" in back.text
        assert "Gizli Meta" not in caplog.text and "Gizli Meta" not in back.text
        for secret in SECRETS:
            assert secret not in caplog.text


def test_every_refusal_on_return_logs_and_shows_no_secret(api_client: TestClient, db_session: Session, fixed_now, caplog):
    """Revision 2 VERIFY F-1: each refusal branch of the return (missing permission, more than one
    account, personal account, a failed profile read) logs only its outcome — never the token, the app
    secret or the app access token — and the page carries none of them."""
    import os

    caplog.set_level(logging.DEBUG)
    app_token = f"{os.environ.get('INSTAGRAM_APP_ID', '1234567890')}|{APP_SECRET}"
    with fake_instagram() as ig:
        s = Setup()

        def back(expected: str) -> None:
            page = connect(s.manager, s.ws["id"])
            assert f"instagram={expected}" in page.text
            for secret in (*SECRETS, app_token):
                assert secret not in page.text

        ig.permissions = frozenset({"instagram_basic"})
        back("missing_permission")
        ig.permissions = frozenset({"instagram_basic", "instagram_manage_insights"})
        ig.many_accounts = True
        back("many_accounts")
        ig.many_accounts = False
        ig.personal = True
        back("not_professional")
        ig.personal = False
        # spec 0022 R-12: Meta's temporary error has its own result ("busy")
        for code, result in (("INSTAGRAM_BROKEN", "failed"), ("INSTAGRAM_BUSY", "busy")):
            ig.profile_error = code
            back(result)
        assert caplog.text  # the outcomes were logged
        for secret in (*SECRETS, app_token):
            assert secret not in caplog.text
        assert db_session.query(InstagramConnection).count() == 0


def test_raw_instagram_data_never_stored_or_logged(api_client: TestClient, db_session: Session, fixed_now, caplog):
    """AC-7 / R-10: after an analysis — and after a failed one — no caption, biography or raw statistic
    is in the database, a log, or an error message; only the analysis is stored."""
    from tests.instagram_flow import BIO, SECRET_CAPTION, analysis_url, fake_creator_ai

    caplog.set_level(logging.DEBUG)
    with fake_instagram(), fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        ok = s.editor.post(analysis_url(s.ws["id"]))
        assert ok.status_code == 200
        ai.answer = {"niche": "eksik"}  # AI_BAD_OUTPUT after Instagram was read
        bad = s.editor.post(analysis_url(s.ws["id"]))
        assert bad.json()["error"]["code"] == "AI_BAD_OUTPUT"
        ai.answer = None
        ai.error = "AI_TIMEOUT"
        timeout = s.editor.post(analysis_url(s.ws["id"]))
        stored = _all_text(db_session)
        # (audience labels such as a city are aggregate percentages, kept on purpose — R-10)
        for raw in (SECRET_CAPTION, BIO, "menemen tarifi", "@arkadas.hesabi"):
            assert raw not in stored, raw
            assert raw not in caplog.text, raw
            assert raw not in bad.text and raw not in timeout.text
        for secret in SECRETS:
            assert secret not in caplog.text and secret not in ok.text
        # the analysis itself is stored and shown; the response carries only R-10's fields
        a = ok.json()["analysis"]
        assert set(a) == {
            "periodStart", "periodEnd", "stats", "fewPosts", "captionsMissing", "text", "audience",
            "topPosts", "generatedAt", "generatedBy",
        }
        assert set(a["topPosts"][0]) == {"rank", "type", "postedAt", "engagement", "permalink", "why"}
        assert "creator analysis outcome=ok" in caplog.text
        assert "creator analysis outcome=AI_BAD_OUTPUT" in caplog.text


def test_unexpected_failure_answers_a_fixed_code_and_logs_no_data(api_client: TestClient, db_session: Session, fixed_now, caplog):
    """Review round 1 L-3: an error nobody planned for (here carrying a caption in its message) ends as a
    fixed 500 INTERNAL_ERROR; the log names only the error type, the run is released and no right is used."""
    from app.models import CreatorAnalysis, CreatorAnalysisDailyUsage, CreatorAnalysisRun
    from tests.instagram_flow import SECRET_CAPTION, analysis_url, fake_creator_ai

    caplog.set_level(logging.DEBUG)
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])

        def broken(payload, timeout):
            raise RuntimeError(f"{SECRET_CAPTION} beklenmeyen")

        ai.analyze = broken  # type: ignore[method-assign]
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
        assert SECRET_CAPTION not in r.text and SECRET_CAPTION not in caplog.text
        assert "Traceback" not in caplog.text
        assert "creator analysis failed unexpectedly: RuntimeError" in caplog.text
        db_session.expire_all()
        assert db_session.query(CreatorAnalysisRun).count() == 0
        assert db_session.query(CreatorAnalysis).count() == 0
        assert sum(u.used for u in db_session.query(CreatorAnalysisDailyUsage).all()) == 0
        after = s.viewer.get(analysis_url(s.ws["id"])).json()
        assert after["running"] is False and after["remainingToday"] == 3
        assert ig.tokens_used  # Instagram was read before the failure
