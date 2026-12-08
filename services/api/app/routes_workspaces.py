"""Spec 0010: workspaces (R-3), their members and roles (R-5), with strict isolation (R-6)."""

from typing import Any

from fastapi import APIRouter, Body, Depends, Response
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import (
    Member,
    current_member,
    load_workspace,
    owner_only,
    require_manager_role,
    require_owner,
)
from .clock import now_utc
from .db import get_db
from .errors import APIError
from .models import Workspace, WorkspaceMember
from .org_state import get_organization, is_active_member
from .routes_org import active_users, visible_workspaces, workspace_view
from .workspace_rules import name_key, validate_role_body, validate_workspace

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def name_taken() -> APIError:
    return APIError(
        status_code=409, code="WORKSPACE_NAME_TAKEN", message="Bu adla bir şirket zaten var."
    )


def member_counts(db: Session, ids: list[str]) -> dict[str, int]:
    if not ids:
        return {}
    rows = (
        db.query(WorkspaceMember.workspace_id, func.count())
        .filter(WorkspaceMember.workspace_id.in_(ids))
        .group_by(WorkspaceMember.workspace_id)
        .all()
    )
    return {wid: int(n) for wid, n in rows}


@router.get("")
def list_workspaces(member: Member = Depends(current_member), db: Session = Depends(get_db)):
    pairs = visible_workspaces(db, member)
    counts = member_counts(db, [ws.id for ws, _ in pairs])
    # the owner counts in every workspace (always Yönetici, R-5)
    return {
        "workspaces": [
            workspace_view(ws, role, counts.get(ws.id, 0) + 1) for ws, role in pairs
        ]
    }


@router.post("", status_code=201)
def create_workspace(
    body: Any = Body(default=None),
    member: Member = Depends(require_owner),
    db: Session = Depends(get_db),
):
    data = validate_workspace(body, partial=False)
    key = name_key(data["name"])
    if db.query(Workspace).filter(Workspace.name_key == key).first():
        raise name_taken()
    now = now_utc()
    ws = Workspace(
        name=data["name"],
        name_key=key,
        kind=data["kind"],
        description=data.get("description", ""),
        created_at=now,
        updated_at=now,
    )
    db.add(ws)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise name_taken() from None
    db.refresh(ws)
    return {"workspace": workspace_view(ws, "manager", 1)}


@router.get("/{workspace_id}")
def get_workspace(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, role = load_workspace(db, member, workspace_id)
    return {"workspace": workspace_view(ws, role)}


@router.patch("/{workspace_id}")
def edit_workspace(
    workspace_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, _ = load_workspace(db, member, workspace_id)  # a workspace you cannot see stays "not found"
    if not member.owner:
        raise owner_only()
    data = validate_workspace(body, partial=True)
    if "name" in data:
        key = name_key(data["name"])
        clash = db.query(Workspace).filter(Workspace.name_key == key, Workspace.id != ws.id).first()
        if clash:
            raise name_taken()
        ws.name = data["name"]
        ws.name_key = key
    if "kind" in data:
        ws.kind = data["kind"]
    if "description" in data:
        ws.description = data["description"]
    ws.updated_at = now_utc()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise name_taken() from None
    db.refresh(ws)
    return {"workspace": workspace_view(ws, "manager")}


def members_payload(db: Session, ws: Workspace) -> dict[str, Any]:
    org = get_organization(db)
    assert org is not None
    roles = {r.user_id: r.role for r in db.query(WorkspaceMember).filter(WorkspaceMember.workspace_id == ws.id)}
    members: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    for user in active_users(db):
        if user.id == org.owner_user_id:
            members.append({"id": user.id, "email": user.email, "role": "manager", "isOwner": True})
        elif user.id in roles:
            members.append({"id": user.id, "email": user.email, "role": roles[user.id], "isOwner": False})
        else:
            candidates.append({"id": user.id, "email": user.email})
    return {"members": members, "candidates": candidates}


@router.get("/{workspace_id}/members")
def list_workspace_members(
    workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)
):
    ws, role = load_workspace(db, member, workspace_id)
    require_manager_role(role)
    return members_payload(db, ws)


def _target(db: Session, ws: Workspace, user_id: str) -> None:
    org = get_organization(db)
    assert org is not None
    if user_id == org.owner_user_id:
        raise APIError(
            status_code=403,
            code="OWNER_PROTECTED",
            message="Organizasyon sahibinin rolü değiştirilemez.",
        )
    if not is_active_member(db, user_id):
        raise APIError(status_code=404, code="MEMBER_NOT_FOUND", message="Üye bulunamadı.")


@router.put("/{workspace_id}/members/{user_id}")
def set_member_role(
    workspace_id: str,
    user_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    """Add an organization member to the workspace with a role, or change the role (R-5)."""
    ws, role = load_workspace(db, member, workspace_id)
    require_manager_role(role)
    new_role = validate_role_body(body)
    _target(db, ws, user_id)
    # review L-3: one atomic upsert, so two first grants at the same moment cannot both insert
    db.execute(
        pg_insert(WorkspaceMember)
        .values(workspace_id=ws.id, user_id=user_id, role=new_role, created_at=now_utc())
        .on_conflict_do_update(
            index_elements=[WorkspaceMember.workspace_id, WorkspaceMember.user_id],
            set_={"role": new_role},
        )
    )
    db.commit()
    return members_payload(db, ws)


@router.delete("/{workspace_id}/members/{user_id}", status_code=204)
def remove_from_workspace(
    workspace_id: str, user_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)
):
    ws, role = load_workspace(db, member, workspace_id)
    require_manager_role(role)
    _target(db, ws, user_id)
    deleted = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == ws.id, WorkspaceMember.user_id == user_id)
        .delete()
    )
    db.commit()
    if not deleted:
        raise APIError(status_code=404, code="MEMBER_NOT_FOUND", message="Üye bulunamadı.")
    return Response(status_code=204)
