"""Spec 0010: the organization's records as the server holds them (no HTTP)."""

from sqlalchemy.orm import Session

from .models import Organization, OrgMember, User


def get_organization(db: Session) -> Organization | None:
    return db.query(Organization).first()


def is_owner(db: Session, user: User) -> bool:
    org = get_organization(db)
    return org is not None and org.owner_user_id == user.id


def membership(db: Session, user_id: str) -> OrgMember | None:
    return db.query(OrgMember).filter(OrgMember.user_id == user_id).first()


def is_active_member(db: Session, user_id: str) -> bool:
    row = membership(db, user_id)
    return row is not None and row.removed_at is None


def is_removed_member(db: Session, user_id: str) -> bool:
    row = membership(db, user_id)
    return row is not None and row.removed_at is not None


def user_payload(db: Session, user: User) -> dict[str, object]:
    """The user as login, refresh and /api/auth/me return it. `role` is the old 0008 account role with no
    permission meaning (its removal is B-022, spec 0012 Revision 1); permissions come from isOwner and
    the workspace roles."""
    return {
        "id": str(user.id),
        "email": str(user.email),
        "role": str(user.role),
        "isOwner": is_owner(db, user),
        "mustChangePassword": bool(user.must_change_password),
        "createdAt": user.created_at.isoformat(),
    }
