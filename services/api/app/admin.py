import argparse
import sys

from sqlalchemy.orm import Session

from .db import get_session_factory
from .models import User


def grant_admin(email: str, db: Session | None = None) -> bool:
    """Grant admin role to a user identified by email."""
    normalized_email = email.strip().lower()

    if db is not None:
        user = db.query(User).filter(User.email == normalized_email).first()
        if not user:
            return False
        user.role = "admin"
        db.commit()
        return True

    factory = get_session_factory()
    with factory() as session:
        user = session.query(User).filter(User.email == normalized_email).first()
        if not user:
            return False
        user.role = "admin"
        session.commit()
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description="BDM Media Admin CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    grant_parser = subparsers.add_parser("grant-admin", help="Grant admin role to an email")
    grant_parser.add_argument("email", help="Target user email")

    args = parser.parse_args()

    if args.command == "grant-admin":
        success = grant_admin(args.email)
        if success:
            print(f"Successfully granted admin role to {args.email}")
            sys.exit(0)
        else:
            print(f"Error: User not found with email: {args.email}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
