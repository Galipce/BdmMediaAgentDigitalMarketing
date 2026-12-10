"""Spec 0015: a brand's contacts (C-1, C-4, C-5).

Access as 0012 (`brand_workspace` → the brand by id AND workspace): editors and managers change
contacts, a viewer reads them through the brand detail only (CB-1). Every change locks the brand row
(SELECT ... FOR UPDATE), so two concurrent adds never make a sixth contact and one address is never
saved twice (G-6); the unique indexes back that. Every change answers with the whole list.

Contact data (sensitive area: contact-data): addresses and names are never logged and never put in a
rejection (CB-8).
"""

from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member
from .contact_rules import PER_BRAND, contact_error, email_key, validate_contact
from .db import get_db
from .models import Brand, BrandContact
from .routes_brands import (
    brand_workspace,
    contacts_payload,
    find_brand,
    new_contact,
    ordered_contacts,
    require_writer,
)

router = APIRouter(prefix="/api/workspaces/{workspace_id}/brands/{brand_id}/contacts", tags=["contacts"])


def _locked_brand(db: Session, member: Member, workspace_id: str, brand_id: str) -> Brand:
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    return find_brand(db, ws, brand_id, lock=True)


def _find(db: Session, brand: Brand, contact_id: str) -> BrandContact:
    c = (
        db.query(BrandContact)
        .filter(BrandContact.id == contact_id, BrandContact.brand_id == brand.id)
        .one_or_none()
    )
    if c is None:
        db.rollback()
        raise contact_error("CONTACT_NOT_FOUND")
    return c


def _taken(db: Session, brand: Brand, key: str, exclude: str | None) -> bool:
    q = db.query(BrandContact.id).filter(BrandContact.brand_id == brand.id, BrandContact.email_key == key)
    if exclude is not None:
        q = q.filter(BrandContact.id != exclude)
    return q.first() is not None


def _commit(db: Session) -> None:
    """The brand lock already queues writers; a unique index still answers as taken, never a 500."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise contact_error("CONTACT_EMAIL_TAKEN") from None


@router.post("", status_code=201)
def add_contact(
    workspace_id: str,
    brand_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    data = validate_contact(body, partial=False)
    brand = find_brand(db, ws, brand_id, lock=True)
    count = db.query(BrandContact).filter(BrandContact.brand_id == brand.id).count()
    if count >= PER_BRAND:
        db.rollback()
        raise contact_error("CONTACT_LIMIT")
    if _taken(db, brand, email_key(data["email"]), None):
        db.rollback()
        raise contact_error("CONTACT_EMAIL_TAKEN")
    db.add(new_contact(brand, data["email"], data.get("name", ""), primary=count == 0))
    _commit(db)
    return contacts_payload(db, brand.id)


@router.patch("/{contact_id}")
def edit_contact(
    workspace_id: str,
    brand_id: str,
    contact_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    data = validate_contact(body, partial=True)
    brand = find_brand(db, ws, brand_id, lock=True)
    c = _find(db, brand, contact_id)
    if "email" in data:
        key = email_key(data["email"])
        if _taken(db, brand, key, c.id):
            db.rollback()
            raise contact_error("CONTACT_EMAIL_TAKEN")
        c.email, c.email_key = data["email"], key
    if "name" in data:
        c.name = data["name"]
    _commit(db)  # G-6: the last save wins
    return contacts_payload(db, brand.id)


@router.delete("/{contact_id}")
def delete_contact(
    workspace_id: str,
    brand_id: str,
    contact_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    brand = _locked_brand(db, member, workspace_id, brand_id)
    c = _find(db, brand, contact_id)
    was_primary = c.is_primary
    db.delete(c)
    db.flush()
    if was_primary:
        # CB-2: the next contact in the list becomes primary, in the same transaction
        nxt = ordered_contacts(db, brand.id)
        if nxt:
            nxt[0].is_primary = True
    _commit(db)
    return contacts_payload(db, brand.id)


@router.post("/{contact_id}/primary")
def make_primary(
    workspace_id: str,
    brand_id: str,
    contact_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    brand = _locked_brand(db, member, workspace_id, brand_id)
    c = _find(db, brand, contact_id)
    if not c.is_primary:
        db.query(BrandContact).filter(BrandContact.brand_id == brand.id, BrandContact.is_primary.is_(True)).update(
            {BrandContact.is_primary: False}, synchronize_session="fetch"
        )
        db.flush()  # the old primary is cleared before the partial unique index sees the new one
        c.is_primary = True
    _commit(db)
    return contacts_payload(db, brand.id)
