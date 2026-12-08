"""Spec 0010 AC-2 and AC-10: the one-time setup command and the move of existing accounts."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import setup_cli
from app.models import Organization, OrgMember, User, WorkspaceMember
from tests.conftest import create_user
from tests.org_flow import login, new_client

SECRET = "kurulumSifresi-77"


def run_cli(monkeypatch: pytest.MonkeyPatch, answers: list[str], *args: str) -> int:
    it = iter(answers)
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda prompt="": next(it))
    return setup_cli.main(["init-org", *args])


def test_init_creates_org_and_owner(api_client: TestClient, db_session: Session, monkeypatch, capsys):
    rc = run_cli(monkeypatch, [SECRET, SECRET], "--name", "BDM Media", "--owner-email", "Sahip@Ornek.com ")
    assert rc == 0
    org = db_session.query(Organization).one()
    assert org.name == "BDM Media"
    owner = db_session.get(User, org.owner_user_id)
    assert owner is not None and owner.email == "sahip@ornek.com"
    assert owner.must_change_password is False

    # the owner signs in and the organization name heads the panel's data
    c = login("sahip@ornek.com", SECRET)
    me = c.get("/api/me").json()
    assert me["organization"] == {"name": "BDM Media"}
    assert me["user"]["isOwner"] is True
    assert "Organizasyon kuruldu: BDM Media" in capsys.readouterr().out


def test_second_run_rejected_unchanged(api_client: TestClient, db_session: Session, monkeypatch, capsys):
    assert run_cli(monkeypatch, [SECRET, SECRET], "--name", "BDM Media", "--owner-email", "sahip@ornek.com") == 0
    capsys.readouterr()
    before = [(o.id, o.name, o.owner_user_id) for o in db_session.query(Organization).all()]
    users_before = db_session.query(User).count()

    asked: list[str] = []
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda prompt="": asked.append(prompt) or "x" * 12)
    rc = setup_cli.main(["init-org", "--name", "Başka", "--owner-email", "baska@ornek.com"])
    assert rc == 1
    assert "ORG_EXISTS" in capsys.readouterr().err
    assert asked == []  # refused before asking for a password
    db_session.expire_all()
    assert [(o.id, o.name, o.owner_user_id) for o in db_session.query(Organization).all()] == before
    assert db_session.query(User).count() == users_before

    # the same rule holds inside init_org itself
    with pytest.raises(setup_cli.SetupError) as err:
        setup_cli.init_org(db_session, "Başka", "baska@ornek.com", "x" * 12, org_now())
    assert err.value.code == "ORG_EXISTS"


def org_now():
    from app.clock import now_utc

    return now_utc()


def test_password_not_in_output_or_logs(api_client: TestClient, db_session: Session, monkeypatch, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    rc = run_cli(monkeypatch, [SECRET, SECRET], "--name", "BDM Media", "--owner-email", "sahip@ornek.com")
    assert rc == 0
    out = capsys.readouterr()
    assert SECRET not in out.out and SECRET not in out.err
    assert SECRET not in caplog.text
    owner = db_session.query(User).filter_by(email="sahip@ornek.com").one()
    assert SECRET not in owner.password_hash
    assert owner.password_hash.startswith("$argon2id$")

    # mismatched entries change nothing
    db_session.query(Organization).delete()
    db_session.commit()
    rc = run_cli(monkeypatch, [SECRET, SECRET + "x"], "--name", "BDM Media", "--owner-email", "sahip@ornek.com")
    assert rc == 1
    out = capsys.readouterr()
    assert "PASSWORD_MISMATCH" in out.err
    assert SECRET not in out.out and SECRET not in out.err
    assert db_session.query(Organization).count() == 0


def test_existing_users_become_roleless_members(api_client: TestClient, db_session: Session, monkeypatch):
    # 0008/0009 accounts exist before the organization (AC-10, R-9, plan R-4)
    brand = create_user("marka@ornek.com", "markaSifresi123", role="brand")
    creator = create_user("creator@ornek.com", "creatorSifre123", role="creator")
    galip = create_user("galip@ornek.com", "eskiSifresi123", role="brand")

    rc = run_cli(monkeypatch, [SECRET, SECRET], "--name", "BDM Media", "--owner-email", "galip@ornek.com")
    assert rc == 0
    org = db_session.query(Organization).one()
    assert org.owner_user_id == galip.id  # the existing account became the owner
    for u in (brand, creator, galip):
        row = db_session.get(OrgMember, u.id)
        assert row is not None and row.removed_at is None
    assert db_session.query(WorkspaceMember).count() == 0
    assert db_session.query(User).count() == 3  # nobody lost an account

    # the owner's new password works, the old one no longer does
    assert new_client().post("/api/auth/login", json={"email": "galip@ornek.com", "password": "eskiSifresi123"}).status_code == 401
    login("galip@ornek.com", SECRET)

    # an old account still signs in, is a member and sees no workspace and no data
    c = login("marka@ornek.com", "markaSifresi123")
    me = c.get("/api/me").json()
    assert me["user"]["isOwner"] is False
    assert me["workspaces"] == []
    assert c.get("/api/workspaces").json() == {"workspaces": []}


def test_existing_owner_account_sessions_end(api_client: TestClient, db_session: Session, monkeypatch):
    """Review M-2: a session opened on the owner's address before setup does not carry on as the owner."""
    create_user("galip@ornek.com", "eskiSifresi123", role="brand")
    early = login("galip@ornek.com", "eskiSifresi123")
    assert early.get("/api/auth/me").status_code == 200

    rc = run_cli(monkeypatch, [SECRET, SECRET], "--name", "BDM Media", "--owner-email", "galip@ornek.com")
    assert rc == 0

    for method, path in (("get", "/api/auth/me"), ("get", "/api/me"), ("get", "/api/workspaces"), ("post", "/api/auth/refresh")):
        resp = getattr(early, method)(path)
        assert resp.status_code == 401, (method, path, resp.text)
    # the owner signs in again with the password set at setup
    assert login("galip@ornek.com", SECRET).get("/api/me").json()["user"]["isOwner"] is True
