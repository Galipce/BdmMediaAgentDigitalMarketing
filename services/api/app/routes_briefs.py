"""Brief endpoints (spec 0009). Business rules live in app.brief_rules; this module
handles identity, visibility, row locking and persistence.

Every operation that changes a brief locks its row (SELECT ... FOR UPDATE) and applies
the rules to the state read under that lock (plan 0009 R-4).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import brief_rules as rules
from .clock import now_utc
from .db import get_db
from .errors import APIError
from .models import Brief, BriefApplication, User
from .org_state import is_owner
from .routes_auth import get_current_user

router = APIRouter(tags=["briefs"])


@dataclass(frozen=True)
class BriefActor:
    """Who acts on a brief. Spec 0010 parks the briefs (plan R-3) and drops the platform admin (R-5a):
    the organization owner now holds the old admin's reach; everyone else keeps the 0009 role."""

    id: str
    role: str


def get_brief_actor(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> BriefActor:
    if is_owner(db, user):
        return BriefActor(id=str(user.id), role="admin")
    # review M-3: an account granted the old platform admin (0008 grant command) keeps that value in
    # users.role; it is no role any more, so it reaches no brief (can_view knows only brand/creator)
    role = str(user.role)
    return BriefActor(id=str(user.id), role="none" if role == "admin" else role)

NOT_FOUND = ("BRIEF_NOT_FOUND", "Brief bulunamadı ya da görüntüleme yetkiniz yok.")
RULE_STATUS = {"UNAUTHORIZED_ROLE": 403, "IDOR_VIOLATION": 403}


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def not_found() -> APIError:
    return APIError(status_code=404, code=NOT_FOUND[0], message=NOT_FOUND[1])


def unauthorized_role(message: str) -> APIError:
    return APIError(status_code=403, code="UNAUTHORIZED_ROLE", message=message)


def validation_failed(details: list[dict[str, str]]) -> APIError:
    return APIError(
        status_code=422,
        code="VALIDATION_FAILED",
        message="Girilen bilgiler geçersiz.",
        details=list(details),
    )


def rule_error(err: rules.RuleError) -> APIError:
    return APIError(
        status_code=RULE_STATUS.get(err.code, 409), code=err.code, message=err.message
    )


async def read_object(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise validation_failed(
            [rules.detail("body", "FIELD_TYPE", "İstek gövdesi bir JSON nesnesi olmalıdır.")]
        )
    return body


def visible(brief: Brief, user: BriefActor) -> bool:
    return rules.can_view(
        role=user.role,
        user_id=user.id,
        brand_id=brief.brand_id,
        status=brief.status,
        assigned_creator_id=brief.assigned_creator_id,
    )


def load_visible(db: Session, brief_id: str, user: BriefActor, *, lock: bool) -> Brief:
    query = db.query(Brief).filter(Brief.id == brief_id)
    if lock:
        query = query.with_for_update()
    brief = query.one_or_none()
    if brief is None or not visible(brief, user):
        raise not_found()
    return brief


def serialize(
    db: Session, brief: Brief, user: BriefActor, *, applicant_count: int | None = None
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": brief.id,
        "title": brief.title,
        "description": brief.description,
        "category": brief.category,
        "budgetCents": brief.budget_cents,
        "deadline": iso(brief.deadline),
        "status": brief.status,
        "guidelines": list(brief.guidelines or []),
        "createdAt": iso(brief.created_at),
        "updatedAt": iso(brief.updated_at),
    }
    is_manager = user.role == "admin" or (user.role == "brand" and brief.brand_id == user.id)
    is_assignee = brief.assigned_creator_id is not None and brief.assigned_creator_id == user.id
    if is_manager:
        if brief.assigned_creator_id:
            out["assignedCreatorId"] = brief.assigned_creator_id
            assignee = db.get(User, brief.assigned_creator_id)
            if assignee is not None:
                out["assignedCreatorEmail"] = assignee.email
        if applicant_count is None:
            applicant_count = (
                db.query(func.count(BriefApplication.id))
                .filter(
                    BriefApplication.brief_id == brief.id,
                    BriefApplication.status == "active",
                )
                .scalar()
            )
        out["applicantCount"] = int(applicant_count or 0)
    if is_assignee:
        out["assignedCreatorId"] = brief.assigned_creator_id
    if (is_manager or is_assignee) and brief.deliverable_url:
        out["deliverableUrl"] = brief.deliverable_url
    if user.role == "creator":
        app_row = (
            db.query(BriefApplication)
            .filter(
                BriefApplication.brief_id == brief.id,
                BriefApplication.creator_id == user.id,
                BriefApplication.status == "active",
            )
            .one_or_none()
        )
        if app_row is not None:
            out["myApplication"] = {"status": "active", "appliedAt": iso(app_row.created_at)}
    return out


# --- list / create ----------------------------------------------------------------


@router.get("/api/briefs")
def list_briefs(
    view: str = "open",
    status: str | None = None,
    user: BriefActor = Depends(get_brief_actor),
    db: Session = Depends(get_db),
):
    query = db.query(Brief)
    if user.role == "brand":
        query = query.filter(Brief.brand_id == user.id)
    elif user.role == "creator":
        if view == "mine":
            query = query.filter(Brief.assigned_creator_id == user.id)
        else:
            query = query.filter(Brief.status == "published")
    elif user.role != "admin":
        # review M-3: only the owner (admin reach), brands and creators list briefs; any other role sees none
        return {"briefs": []}
    if status:
        query = query.filter(Brief.status == status)
    briefs = query.order_by(Brief.updated_at.desc(), Brief.id.desc()).all()
    return {"briefs": [serialize(db, b, user) for b in briefs]}


@router.post("/api/briefs", status_code=201)
async def create_brief(
    request: Request,
    user: BriefActor = Depends(get_brief_actor),
    db: Session = Depends(get_db),
):
    body = await read_object(request)
    if user.role != "brand":
        raise unauthorized_role("Yetkisiz işlem: brief yalnızca 'brand' rolüyle oluşturulur.")
    now = now_utc()
    details = rules.null_and_unknown_details(body, (*rules.EDITABLE_FIELDS, "publish"))
    clean, field_errors = rules.validate_brief_fields(body, now, partial=False)
    details.extend(field_errors)
    publish = body.get("publish", False)
    if publish is not None and not isinstance(publish, bool):
        details.append(rules.detail("publish", "FIELD_TYPE", "'publish' true ya da false olmalıdır."))
    if details:
        raise validation_failed(details)
    brief = Brief(
        brand_id=user.id,
        title=clean["title"],
        description=clean["description"],
        category=clean["category"],
        budget_cents=clean["budgetCents"],
        deadline=clean["deadline"],
        guidelines=clean.get("guidelines", []),
        status="published" if publish else "draft",
        created_at=now,
        updated_at=now,
    )
    db.add(brief)
    db.commit()
    db.refresh(brief)
    return {"brief": serialize(db, brief, user, applicant_count=0)}


# --- detail / edit ---------------------------------------------------------------


@router.get("/api/briefs/{brief_id}")
def get_brief(
    brief_id: str, user: BriefActor = Depends(get_brief_actor), db: Session = Depends(get_db)
):
    brief = load_visible(db, brief_id, user, lock=False)
    return {"brief": serialize(db, brief, user)}


@router.patch("/api/briefs/{brief_id}")
async def edit_brief(
    brief_id: str,
    request: Request,
    user: BriefActor = Depends(get_brief_actor),
    db: Session = Depends(get_db),
):
    body = await read_object(request)
    brief = load_visible(db, brief_id, user, lock=True)
    if user.role != "brand" or brief.brand_id != user.id:
        raise unauthorized_role("Yetkisiz işlem: taslağı yalnızca sahibi marka düzenleyebilir.")
    # The lock is the rule that applies first: a published brief is locked whatever the body says.
    if brief.status != "draft":
        raise APIError(
            status_code=409,
            code="BRIEF_LOCKED",
            message="Yayınlanmış bir briefin içeriği değiştirilemez.",
        )
    now = now_utc()
    details = rules.null_and_unknown_details(body, rules.EDITABLE_FIELDS)
    clean, field_errors = rules.validate_brief_fields(body, now, partial=True)
    details.extend(field_errors)
    if details:
        raise validation_failed(details)
    columns = {
        "title": "title",
        "description": "description",
        "category": "category",
        "budgetCents": "budget_cents",
        "deadline": "deadline",
        "guidelines": "guidelines",
    }
    if clean:
        for key, value in clean.items():
            setattr(brief, columns[key], value)
        brief.updated_at = now
    db.commit()
    db.refresh(brief)
    return {"brief": serialize(db, brief, user)}


# --- transitions -----------------------------------------------------------------

TRANSITION_FIELDS = ("to", "expectedStatus", "assignedCreatorId", "deliverableUrl")


def _validate_transition_body(body: dict[str, Any]) -> list[dict[str, str]]:
    details = rules.null_and_unknown_details(body, TRANSITION_FIELDS)
    for key in ("to", "expectedStatus"):
        value = body.get(key)
        if key in body and value is None:
            continue
        if not isinstance(value, str) or value not in rules.STATUSES:
            details.append(rules.detail(key, "FIELD_TYPE", f"'{key}' geçerli bir brief durumu olmalıdır."))
    for key in ("assignedCreatorId", "deliverableUrl"):
        if key in body and body[key] is not None and not isinstance(body[key], str):
            details.append(rules.detail(key, "FIELD_TYPE", f"'{key}' metin olmalıdır."))
    return details


@router.post("/api/briefs/{brief_id}/transitions")
async def transition_brief(
    brief_id: str,
    request: Request,
    user: BriefActor = Depends(get_brief_actor),
    db: Session = Depends(get_db),
):
    body = await read_object(request)
    details = _validate_transition_body(body)
    if details:
        raise validation_failed(details)
    brief = load_visible(db, brief_id, user, lock=True)
    if brief.status != body["expectedStatus"]:
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "BRIEF_CHANGED",
                    "message": "Brief bu arada değişti. Güncel hali gösteriliyor.",
                    "details": [],
                },
                "brief": serialize(db, brief, user),
            },
        )
    target = body["to"]
    try:
        result = rules.apply_transition(
            rules.BriefState(
                status=brief.status,
                brand_id=brief.brand_id,
                assigned_creator_id=brief.assigned_creator_id,
                deliverable_url=brief.deliverable_url,
            ),
            target,
            actor_role=user.role,
            actor_id=user.id,
            assigned_creator_id=body.get("assignedCreatorId"),
            deliverable_url=body.get("deliverableUrl"),
        )
    except rules.RuleError as err:
        raise rule_error(err) from None

    now = now_utc()
    if target == "published" and not rules.deadline_in_range(brief.deadline, now):
        raise validation_failed([rules.deadline_range_detail()])
    if target == "assigned" and brief.status == "published":
        has_application = (
            db.query(BriefApplication.id)
            .filter(
                BriefApplication.brief_id == brief.id,
                BriefApplication.creator_id == result.assigned_creator_id,
                BriefApplication.status == "active",
            )
            .first()
        )
        if has_application is None:
            raise APIError(
                status_code=409,
                code="NOT_AN_APPLICANT",
                message="Yalnızca bu briefe etkin başvurusu olan bir creator atanabilir.",
            )

    brief.status = result.status
    brief.assigned_creator_id = result.assigned_creator_id
    brief.deliverable_url = result.deliverable_url
    brief.updated_at = now
    db.commit()
    db.refresh(brief)
    return {"brief": serialize(db, brief, user)}


# --- applications ----------------------------------------------------------------


@router.post("/api/briefs/{brief_id}/applications", status_code=201)
def apply_to_brief(
    brief_id: str, user: BriefActor = Depends(get_brief_actor), db: Session = Depends(get_db)
):
    brief = load_visible(db, brief_id, user, lock=True)
    if user.role != "creator":
        raise unauthorized_role("Yetkisiz işlem: briefe yalnızca 'creator' başvurabilir.")
    now = now_utc()
    if brief.status != "published":
        raise APIError(
            status_code=409, code="BRIEF_NOT_OPEN", message="Bu brief başvuruya açık değil."
        )
    if brief.deadline < now:
        raise APIError(
            status_code=409,
            code="DEADLINE_PASSED",
            message="Son teslim tarihi geçmiş bir briefe başvurulamaz.",
        )
    existing = (
        db.query(BriefApplication.id)
        .filter(
            BriefApplication.brief_id == brief.id,
            BriefApplication.creator_id == user.id,
            BriefApplication.status == "active",
        )
        .first()
    )
    already = APIError(
        status_code=409, code="ALREADY_APPLIED", message="Bu briefe zaten başvurdunuz."
    )
    if existing is not None:
        raise already
    application = BriefApplication(
        brief_id=brief.id, creator_id=user.id, status="active", created_at=now
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise already from None
    return {"application": {"status": "active", "appliedAt": iso(now)}}


@router.delete("/api/briefs/{brief_id}/applications/me")
def withdraw_application(
    brief_id: str, user: BriefActor = Depends(get_brief_actor), db: Session = Depends(get_db)
):
    brief = db.query(Brief).filter(Brief.id == brief_id).with_for_update().one_or_none()
    # R-4: an invisible brief answers exactly like a missing one, even to a past applicant.
    if brief is None or not visible(brief, user):
        raise not_found()
    if user.role != "creator":
        raise unauthorized_role("Yetkisiz işlem: başvuruyu yalnızca 'creator' geri çekebilir.")
    application = (
        db.query(BriefApplication)
        .filter(
            BriefApplication.brief_id == brief.id,
            BriefApplication.creator_id == user.id,
            BriefApplication.status == "active",
        )
        .one_or_none()
    )
    if application is None or brief.status != "published":
        raise APIError(
            status_code=409,
            code="WITHDRAW_NOT_ALLOWED",
            message="Başvuru yalnızca brief atanmadan önce geri çekilebilir.",
        )
    now = now_utc()
    application.status = "withdrawn"
    application.withdrawn_at = now
    db.commit()
    return {"application": {"status": "withdrawn", "withdrawnAt": iso(now)}}


@router.get("/api/briefs/{brief_id}/applications")
def list_applicants(
    brief_id: str, user: BriefActor = Depends(get_brief_actor), db: Session = Depends(get_db)
):
    brief = load_visible(db, brief_id, user, lock=False)
    if not (user.role == "admin" or (user.role == "brand" and brief.brand_id == user.id)):
        raise unauthorized_role("Yetkisiz işlem: başvuranları yalnızca briefin markası görür.")
    rows = (
        db.query(BriefApplication, User)
        .join(User, User.id == BriefApplication.creator_id)
        .filter(BriefApplication.brief_id == brief.id, BriefApplication.status == "active")
        .order_by(BriefApplication.created_at.asc(), BriefApplication.id.asc())
        .all()
    )
    return {
        "applicants": [
            {"creatorId": u.id, "email": u.email, "appliedAt": iso(a.created_at)}
            for a, u in rows
        ]
    }


@router.get("/api/me/applications")
def my_applications(user: BriefActor = Depends(get_brief_actor), db: Session = Depends(get_db)):
    if user.role != "creator":
        raise unauthorized_role("Yetkisiz işlem: başvurular yalnızca 'creator' içindir.")
    rows = (
        db.query(BriefApplication, Brief)
        .join(Brief, Brief.id == BriefApplication.brief_id)
        .filter(BriefApplication.creator_id == user.id)
        .order_by(BriefApplication.created_at.desc(), BriefApplication.id.desc())
        .all()
    )
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for application, brief in rows:
        if brief.id in seen:
            continue  # latest application per brief
        seen.add(brief.id)
        outcome = rules.application_outcome(
            application_status=application.status,
            creator_id=user.id,
            brief_status=brief.status,
            assigned_creator_id=brief.assigned_creator_id,
        )
        item: dict[str, Any] = {
            "outcome": outcome,
            "title": brief.title,
            "category": brief.category,
            "budgetCents": brief.budget_cents,
            "deadline": iso(brief.deadline),
            "appliedAt": iso(application.created_at),
            "briefVisible": visible(brief, user),
        }
        if item["briefVisible"]:
            item["briefId"] = brief.id
            item["briefStatus"] = brief.status
        items.append(item)
    return {"applications": items}
