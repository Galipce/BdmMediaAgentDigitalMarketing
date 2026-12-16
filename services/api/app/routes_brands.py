"""Spec 0012: the brand pipeline of a creator workspace.

Access (R-6, R-11, plan R-3): the workspace is read through `load_workspace`, so a workspace the member
has no role in answers exactly like a missing one (0010). In a workspace that is not a creator account
every brand request answers BRAND_NOT_FOUND, as does a brand of another workspace. Editors and managers
write; only a manager deletes; a viewer only reads. Stage changes and deletes lock the brand row
(SELECT ... FOR UPDATE) so concurrent requests queue (AC-7).

Contact data (sensitive area: contact-data): e-mail and note are never logged and never put in a
rejection; the list does not carry them at all (R-10, AC-11).
"""

from typing import Any

from fastapi import APIRouter, Body, Depends, Response
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member, load_workspace, require_manager_role
from .brand_rules import instagram_key, name_key, validate_brand, validate_stage_change
from .clock import now_utc
from .db import get_db
from .errors import APIError
from .contact_rules import email_key
from .models import Brand, BrandContact, BrandStageEvent, OutreachDraft, Workspace, generate_uuid7

router = APIRouter(prefix="/api/workspaces/{workspace_id}/brands", tags=["brands"])


def brand_not_found() -> APIError:
    return APIError(status_code=404, code="BRAND_NOT_FOUND", message="Marka bulunamadı.")


def require_writer(role: str) -> None:
    if role not in ("manager", "editor"):
        raise APIError(
            status_code=403,
            code="ROLE_FORBIDDEN",
            message="Bu işlem için bu şirkette Editör ya da Yönetici rolü gerekir.",
        )


def brand_workspace(db: Session, member: Member, workspace_id: str) -> tuple[Workspace, str]:
    ws, role = load_workspace(db, member, workspace_id)
    if ws.kind != "creator":
        raise brand_not_found()  # R-1: a local business has no brands, not even an empty list
    return ws, role


def find_brand(db: Session, ws: Workspace, brand_id: str, *, lock: bool = False) -> Brand:
    query = db.query(Brand).filter(Brand.id == brand_id, Brand.workspace_id == ws.id)
    if lock:
        query = query.with_for_update()
    brand = query.one_or_none()
    if brand is None:
        raise brand_not_found()
    return brand


def last_replies(db: Session, workspace_id: str, brand_id: str | None = None) -> dict[str, str]:
    """Spec 0016 R-5: per brand, the latest reply to its sent e-mails ("Cevap geldi"); one query.
    A delivery failure notice is never counted as a reply (G-4), so it never shows here."""
    q = (
        db.query(OutreachDraft.brand_id, func.max(OutreachDraft.reply_last_at))
        .filter(OutreachDraft.workspace_id == workspace_id, OutreachDraft.reply_count > 0)
        .group_by(OutreachDraft.brand_id)
    )
    if brand_id is not None:
        q = q.filter(OutreachDraft.brand_id == brand_id)
    return {bid: at.isoformat() for bid, at in q.all() if at is not None}


def summary_view(b: Brand, last_reply_at: str | None = None) -> dict[str, Any]:
    return {
        "id": b.id,
        "name": b.name,
        "instagram": b.instagram,
        "category": b.category,
        "stage": b.stage,
        "updatedAt": b.updated_at.isoformat(),
        "lastReplyAt": last_reply_at,
    }


def brand_view(b: Brand) -> dict[str, Any]:
    return {
        **summary_view(b),
        "website": b.website,
        "note": b.note,
        "product": b.product,
        "audience": b.audience,
        "tone": b.tone,
        "createdAt": b.created_at.isoformat(),
    }


def history(db: Session, b: Brand) -> list[dict[str, Any]]:
    rows = (
        db.query(BrandStageEvent)
        .filter(BrandStageEvent.brand_id == b.id)
        .order_by(BrandStageEvent.seq.desc())
        .all()
    )
    return [
        {"id": e.id, "from": e.from_stage, "to": e.to_stage, "by": e.actor_email, "at": e.at.isoformat()}
        for e in rows
    ]


def detail_payload(db: Session, b: Brand) -> dict[str, Any]:
    return {"brand": brand_view(b), "history": history(db, b), **contacts_payload(db, b.id)}


# --- spec 0015: the brand's contacts (shared with routes_contacts) ---------------------------------


def ordered_contacts(db: Session, brand_id: str) -> list[BrandContact]:
    """G-8: the primary contact first, the others in the order they were added."""
    return (
        db.query(BrandContact)
        .filter(BrandContact.brand_id == brand_id)
        .order_by(BrandContact.is_primary.desc(), BrandContact.seq.asc())
        .all()
    )


def contact_view(c: BrandContact) -> dict[str, Any]:
    return {"id": c.id, "email": c.email, "name": c.name, "primary": c.is_primary}


def contacts_payload(db: Session, brand_id: str) -> dict[str, Any]:
    return {"contacts": [contact_view(c) for c in ordered_contacts(db, brand_id)]}


def new_contact(brand: Brand, address: str, name: str, primary: bool) -> BrandContact:
    return BrandContact(
        id=generate_uuid7(),
        brand_id=brand.id,
        email=address,
        email_key=email_key(address),
        name=name,
        is_primary=primary,
        created_at=now_utc(),
    )


def taken_error(clash: Brand, field: str) -> APIError:
    message = (
        "Bu şirkette aynı ada sahip bir marka var."
        if field == "name"
        else "Bu şirkette aynı Instagram kullanıcı adına sahip bir marka var."
    )
    return APIError(
        status_code=409,
        code="BRAND_TAKEN",
        message=message,
        details=[{"field": field, "code": "BRAND_TAKEN", "message": message, "brandId": clash.id, "brandName": clash.name}],
    )


def find_clash(
    db: Session, ws: Workspace, key: str | None, ig_key: str | None, exclude: str | None
) -> APIError | None:
    """The first brand in this workspace with the same name or handle (R-5)."""
    for field, column, value in (("name", Brand.name_key, key), ("instagram", Brand.instagram_key, ig_key)):
        if value is None:
            continue
        query = db.query(Brand).filter(Brand.workspace_id == ws.id, column == value)
        if exclude is not None:
            query = query.filter(Brand.id != exclude)
        clash = query.first()
        if clash is not None:
            return taken_error(clash, field)
    return None


def commit_or_taken(db: Session, ws: Workspace, key: str | None, ig_key: str | None, exclude: str | None) -> None:
    """A concurrent twin wins the unique index: answer it as taken, never as a server error (AC-4)."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        clash = find_clash(db, ws, key, ig_key, exclude)
        if clash is not None:
            raise clash from None
        raise


def record(db: Session, b: Brand, member: Member, from_stage: str | None, to_stage: str) -> None:
    db.add(
        BrandStageEvent(
            brand_id=b.id,
            from_stage=from_stage,
            to_stage=to_stage,
            actor_user_id=member.user.id,
            actor_email=member.user.email,
            at=now_utc(),
        )
    )


@router.get("")
def list_brands(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, _ = brand_workspace(db, member, workspace_id)
    rows = (
        db.query(Brand)
        .filter(Brand.workspace_id == ws.id)
        .order_by(Brand.updated_at.desc(), Brand.id.desc())
        .all()
    )
    replies = last_replies(db, ws.id)
    return {"brands": [summary_view(b, replies.get(b.id)) for b in rows]}


@router.post("", status_code=201)
def create_brand(
    workspace_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    data = validate_brand(body, partial=False)
    key = name_key(data["name"])
    ig_key = instagram_key(data.get("instagram", ""))
    clash = find_clash(db, ws, key, ig_key, None)
    if clash is not None:
        raise clash
    now = now_utc()
    brand = Brand(
        id=generate_uuid7(),  # known before the insert: the event row needs it, no early flush
        workspace_id=ws.id,
        name=data["name"],
        name_key=key,
        instagram=data.get("instagram", ""),
        instagram_key=ig_key,
        website=data.get("website", ""),
        category=data.get("category", ""),
        note=data.get("note", ""),
        product=data.get("product", ""),
        audience=data.get("audience", ""),
        tone=data.get("tone", ""),
        stage=data.get("stage", "candidate"),
        created_at=now,
        updated_at=now,
    )
    db.add(brand)
    record(db, brand, member, None, brand.stage)  # inserted after the brand (foreign key order)
    if data.get("email"):
        # spec 0015 G-2: the e-mail of "Marka ekle" becomes the brand's primary, unnamed contact
        db.add(new_contact(brand, data["email"], "", primary=True))
    commit_or_taken(db, ws, key, ig_key, None)
    db.refresh(brand)
    return detail_payload(db, brand)


@router.get("/{brand_id}")
def get_brand(
    workspace_id: str, brand_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)
):
    ws, _ = brand_workspace(db, member, workspace_id)
    return detail_payload(db, find_brand(db, ws, brand_id))


@router.patch("/{brand_id}")
def edit_brand(
    workspace_id: str,
    brand_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    brand = find_brand(db, ws, brand_id, lock=True)
    data = validate_brand(body, partial=True)
    key = name_key(data["name"]) if "name" in data else None
    ig_key = instagram_key(data["instagram"]) if "instagram" in data else None
    clash = find_clash(db, ws, key, ig_key, brand.id)
    if clash is not None:
        raise clash
    plain = ("website", "category", "note", "product", "audience", "tone")
    before = {f: getattr(brand, f) for f in ("name", "instagram", *plain)}
    if "name" in data and key is not None:
        brand.name, brand.name_key = data["name"], key
    if "instagram" in data:
        brand.instagram, brand.instagram_key = data["instagram"], ig_key
    for field in plain:
        if field in data:
            setattr(brand, field, data[field])
    # G-4: the last save wins; the stage is untouched (AC-5). Review round 1 L-3: a save that changes
    # nothing does not move the brand up the "last changed" list (R-8).
    if any(getattr(brand, f) != v for f, v in before.items()):
        brand.updated_at = now_utc()
    commit_or_taken(db, ws, key, ig_key, brand.id)
    db.refresh(brand)
    return detail_payload(db, brand)


@router.post("/{brand_id}/stage")
def change_stage(
    workspace_id: str,
    brand_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    brand = find_brand(db, ws, brand_id, lock=True)
    to, expected = validate_stage_change(body)
    if brand.stage != expected:
        current = brand.stage
        db.rollback()
        message = "Aşama değişmedi: marka bu arada başka bir üye tarafından güncellendi."
        raise APIError(
            status_code=409,
            code="BRAND_STAGE_CHANGED",
            message=message,
            details=[{"field": "stage", "code": "BRAND_STAGE_CHANGED", "message": message, "currentStage": current}],
        )
    if to != brand.stage:  # the same stage changes nothing and writes no history (AC-6)
        record(db, brand, member, brand.stage, to)
        brand.stage = to
        brand.updated_at = now_utc()
    db.commit()
    db.refresh(brand)
    return detail_payload(db, brand)


@router.delete("/{brand_id}", status_code=204)
def delete_brand(
    workspace_id: str, brand_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_manager_role(role)
    brand = find_brand(db, ws, brand_id, lock=True)
    db.delete(brand)  # its history goes with it (ON DELETE CASCADE, R-7)
    db.commit()
    return Response(status_code=204)
