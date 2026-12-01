"""Spec 0010: the signed-in member, the first-login password and the organization's members."""

from typing import Any

from fastapi import APIRouter, Body, Depends, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member, current_session_member, require_owner
from .clock import now_utc
from .db import get_db
from .errors import APIError
from .models import OrgMember, User, Workspace, WorkspaceMember
from .org_state import get_organization, user_payload
from .passwords import hash_password
from .sessions import revoke_all_user_sessions
from .workspace_rules import validate_member, validate_new_password

router = APIRouter(prefix="/api", tags=["organization"])


def workspace_view(ws: Workspace, role: str, member_count: int | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": ws.id,
        "name": ws.name,
        "kind": ws.kind,
        "description": ws.description,
        "role": role,
    }
    if member_count is not None:
        out["memberCount"] = member_count
    return out


def visible_workspaces(db: Session, member: Member) -> list[tuple[Workspace, str]]:
    """Every workspace the member has a role in, the owner every one (R-5, R-6), by name."""
    if member.owner:
        rows = db.query(Workspace).order_by(Workspace.name_key).all()
        return [(ws, "manager") for ws in rows]
    pairs = (
        db.query(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .filter(WorkspaceMember.user_id == member.user.id)
        .order_by(Workspace.name_key)
        .all()
    )
    return [(ws, role) for ws, role in pairs]


@router.get("/me")
def me(member: Member = Depends(current_session_member), db: Session = Depends(get_db)):
    org = get_organization(db)
    workspaces = [] if member.user.must_change_password else visible_workspaces(db, member)
    return {
        "user": user_payload(db, member.user),
        "organization": {"name": org.name} if org else None,
        "workspaces": [workspace_view(ws, role) for ws, role in workspaces],
    }


@router.post("/me/password", status_code=204)
def set_password(
    body: Any = Body(default=None),
    member: Member = Depends(current_session_member),
    db: Session = Depends(get_db),
):
    """The first-login step (R-4): only while the account still carries the temporary password."""
    new_password = validate_new_password(body)
    user = member.user
    if not user.must_change_password:
        raise APIError(
            status_code=409,
            code="PASSWORD_ALREADY_SET",
            message="Şifreniz zaten belirlendi.",
        )
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.updated_at = now_utc()
    db.commit()
    return Response(status_code=204)


def member_view(db: Session, user: User, owner_id: str) -> dict[str, Any]:
    rows = db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user.id).all()
    return {
        "id": user.id,
        "email": user.email,
        "isOwner": user.id == owner_id,
        "mustChangePassword": bool(user.must_change_password),
        "workspaces": [{"workspaceId": r.workspace_id, "role": r.role} for r in rows],
    }


def active_users(db: Session) -> list[User]:
    return (
        db.query(User)
        .join(OrgMember, OrgMember.user_id == User.id)
        .filter(OrgMember.removed_at.is_(None))
        .order_by(User.email)
        .all()
    )


@router.get("/org/members")
def list_members(member: Member = Depends(require_owner), db: Session = Depends(get_db)):
    org = get_organization(db)
    assert org is not None
    return {"members": [member_view(db, u, org.owner_user_id) for u in active_users(db)]}


def email_taken() -> APIError:
    return APIError(status_code=409, code="EMAIL_TAKEN", message="Bu e-posta adresi zaten kullanımda.")


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(User.email == email).first()


@router.post("/org/members", status_code=201)
def add_member(
    body: Any = Body(default=None),
    member: Member = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """The owner opens an account with a temporary password (R-4); the temporary password is never
    returned (AC-4)."""
    email, temporary_password, grants = validate_member(body)
    if find_user_by_email(db, email):
        raise email_taken()
    workspace_ids = {wid for wid, _ in grants}
    if workspace_ids:
        found = {w.id for w in db.query(Workspace).filter(Workspace.id.in_(workspace_ids)).all()}
        if found != workspace_ids:
            raise APIError(status_code=404, code="WORKSPACE_NOT_FOUND", message="Şirket bulunamadı.")
    now = now_utc()
    user = User(
        email=email,
        password_hash=hash_password(temporary_password),
        must_change_password=True,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    try:
        db.flush()
        db.add(OrgMember(user_id=user.id, joined_at=now))
        for wid, role in dict(grants).items():
            db.add(WorkspaceMember(workspace_id=wid, user_id=user.id, role=role, created_at=now))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise email_taken() from None
    db.refresh(user)
    org = get_organization(db)
    assert org is not None
    return {"member": member_view(db, user, org.owner_user_id)}


@router.delete("/org/members/{user_id}", status_code=204)
def remove_member(user_id: str, member: Member = Depends(require_owner), db: Session = Depends(get_db)):
    """Removing a member ends their sessions and every workspace role at once (R-4, AC-7)."""
    org = get_organization(db)
    assert org is not None
    if user_id == org.owner_user_id:
        raise APIError(status_code=403, code="OWNER_PROTECTED", message="Organizasyon sahibi kaldırılamaz.")
    row = db.query(OrgMember).filter(OrgMember.user_id == user_id, OrgMember.removed_at.is_(None)).first()
    if row is None:
        raise APIError(status_code=404, code="MEMBER_NOT_FOUND", message="Üye bulunamadı.")
    now = now_utc()
    row.removed_at = now
    db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user_id).delete()
    db.commit()
    revoke_all_user_sessions(db, user_id, now, reason="removed")
    return Response(status_code=204)


# the active member who has set a password, for routes_workspaces
__all__ = ["active_users", "current_member", "router", "visible_workspaces", "workspace_view"]
