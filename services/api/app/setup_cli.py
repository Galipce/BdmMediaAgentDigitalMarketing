"""Spec 0010 R-2: the one-time setup that creates the organization and its owner.

    services/api/run python -m app.setup_cli init-org --name "BDM Media" --owner-email owner@example.com

The password is asked twice with hidden input (getpass): it never appears on the screen, in the shell
history or in any output. A second run changes nothing and exits 1 with ORG_EXISTS.

Plan 0010 R-4: an owner email that already has an account makes that account the owner and sets the new
password; every other existing account joins the organization as a member with no workspace role (R-9).
"""

import argparse
import getpass
import sys
from datetime import datetime

from sqlalchemy.orm import Session

from .clock import now_utc
from .db import get_session_factory
from .models import Organization, OrgMember, User
from .passwords import hash_password
from .sessions import revoke_all_user_sessions
from .workspace_rules import EMAIL_REGEX, NAME_MAX, PASSWORD_MAX, PASSWORD_MIN


class SetupError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def init_org(db: Session, name: str, owner_email: str, password: str, now: datetime) -> Organization:
    if db.query(Organization).first() is not None:
        raise SetupError("ORG_EXISTS", "Organizasyon zaten kurulu; hiçbir şey değiştirilmedi.")
    clean_name = name.strip()
    if not 1 <= len(clean_name) <= NAME_MAX:
        raise SetupError("NAME_LENGTH", "Organizasyon adı 1 ile 80 karakter arasında olmalı.")
    email = owner_email.strip().lower()
    if len(email) > 254 or not EMAIL_REGEX.match(email):
        raise SetupError("EMAIL_INVALID", "Geçerli bir e-posta adresi girin.")
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise SetupError("PASSWORD_LENGTH", "Parola 10 ile 128 karakter arasında olmalı.")

    owner = db.query(User).filter(User.email == email).first()
    existing = owner is not None
    if owner is None:
        owner = User(email=email, password_hash=hash_password(password), created_at=now, updated_at=now)
        db.add(owner)
        db.flush()
    else:
        owner.password_hash = hash_password(password)
        owner.updated_at = now
    owner.must_change_password = False

    joined = {m.user_id for m in db.query(OrgMember).all()}
    for user in db.query(User).all():
        if user.id not in joined:
            db.add(OrgMember(user_id=user.id, joined_at=now))
    org = Organization(name=clean_name, owner_user_id=owner.id, created_at=now)
    db.add(org)
    db.commit()
    if existing:
        # review M-2: a session opened on this account before setup (0008 had open registration) must
        # not carry on as the owner; the new password holds from the next sign-in only
        revoke_all_user_sessions(db, owner.id, now, reason="setup")
    db.refresh(org)
    return org


def ask_password() -> str:
    first = getpass.getpass("Sahip şifresi: ")
    second = getpass.getpass("Sahip şifresi (tekrar): ")
    if first != second:
        raise SetupError("PASSWORD_MISMATCH", "Şifreler eşleşmiyor.")
    return first


def utf8_console() -> None:
    """The messages are Turkish; a Windows console (cp1252) cannot print them otherwise."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    utf8_console()
    parser = argparse.ArgumentParser(description="BDM Media kurulum komutu (spec 0010)")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init-org", help="Organizasyonu ve sahibini bir kez oluşturur")
    init.add_argument("--name", required=True, help="Organizasyon adı")
    init.add_argument("--owner-email", required=True, help="Sahibin e-posta adresi")
    args = parser.parse_args(argv)

    factory = get_session_factory()
    with factory() as db:
        try:
            if db.query(Organization).first() is not None:
                raise SetupError("ORG_EXISTS", "Organizasyon zaten kurulu; hiçbir şey değiştirilmedi.")
            password = ask_password()
            org = init_org(db, args.name, args.owner_email, password, now_utc())
        except SetupError as err:
            print(f"{err.code}: {err.message}", file=sys.stderr)
            return 1
    print(f"Organizasyon kuruldu: {org.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
