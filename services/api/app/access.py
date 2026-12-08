"""Spec 0010: who may see and do what, read from the server's records on every request (R-6).

Roles and ownership never come from the client or the token: each request reads the organization, the
membership and the workspace role from the database, so a role change or a removal holds on the very
next request (AC-7). A workspace the member has no role in answers exactly like one that does not exist
(AC-6).
"""

from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy.orm import Session

from .db import get_db
from .errors import APIError
from .models import User, Workspace, WorkspaceMember
from .org_state import is_active_member, is_owner
from .routes_auth import get_current_user


@dataclass
class Member:
    user: User
    owner: bool


def current_session_member(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Member:
    """A signed-in, active organization member (the first-login password step still allowed)."""
    if not is_active_member(db, user.id):
        raise APIError(status_code=401, code="SESSION_REVOKED", message="Oturum geçersiz.")
    return Member(user=user, owner=is_owner(db, user))


def current_member(member: Member = Depends(current_session_member)) -> Member:
    """An active member who has set their own password (R-4, AC-4)."""
    if member.user.must_change_password:
        raise APIError(
            status_code=403,
            code="PASSWORD_CHANGE_REQUIRED",
            message="Devam etmek için önce kendi şifrenizi belirleyin.",
        )
    return member


def require_owner(member: Member = Depends(current_member)) -> Member:
    if not member.owner:
        raise owner_only()
    return member


def owner_only() -> APIError:
    return APIError(
        status_code=403, code="OWNER_ONLY", message="Bu işlemi yalnızca organizasyon sahibi yapabilir."
    )


def workspace_not_found() -> APIError:
    return APIError(status_code=404, code="WORKSPACE_NOT_FOUND", message="Şirket bulunamadı.")


def role_in(db: Session, member: Member, workspace_id: str) -> str | None:
    """The member's role in the workspace: the owner is always manager (R-5)."""
    if member.owner:
        return "manager"
    row = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == member.user.id)
        .first()
    )
    return row.role if row else None


def load_workspace(db: Session, member: Member, workspace_id: str) -> tuple[Workspace, str]:
    """The workspace and the member's role in it; no role answers as a missing workspace (AC-6)."""
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if ws is None:
        raise workspace_not_found()
    role = role_in(db, member, ws.id)
    if role is None:
        raise workspace_not_found()
    return ws, role


def require_manager_role(role: str) -> None:
    if role != "manager":
        raise APIError(
            status_code=403,
            code="ROLE_FORBIDDEN",
            message="Bu işlem için bu şirkette Yönetici rolü gerekir.",
        )
