from datetime import timedelta
from random import SystemRandom
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import delete, select

from app.api.v1.double_dates import Db, RequestBody, Verified, read_scope
from app.matching.preferences import public_attributes
from app.models.double_dates import (
    DatePlan, DoubleDateNotice, GroupVibe, PlanApproval, PlanPreference, PlanRevision, VibeAnswer,
)
from app.security.rate_limit import check_rate_limit
from app.services.chat import aware, chat_write, utcnow
from app.services.features import availability, feature_gate, require
from app.services.double_date_content import PLAN_MENUS, QUESTIONS, STARTERS, date_options
from app.services.double_dates import (
    OPAQUE, clean_text, conflict, delete_notices, fresh_id, group_view, notice, signals, unavailable,
)

router = APIRouter(prefix="/double-dates/groups/{gid}", tags=["Double Date activities"])
Choice = Annotated[int, Field(strict=True, ge=0, le=1)]


class VibeChoices(RequestBody):
    answers: list[Choice | None] = Field(min_length=5, max_length=5)


class Preference(RequestBody):
    option: str = Field(max_length=40)
    strict: bool = Field(strict=True)


class PlanPreferences(RequestBody):
    choices: dict[str, Preference] = Field(min_length=6, max_length=6)
    version: int = Field(ge=0, le=100, strict=True)


class PlanAction(RequestBody):
    action: Literal["approve", "withdraw", "save", "share", "cancel", "revise"]
    version: int = Field(ge=0, le=100, strict=True)
    choices: dict[str, str] = Field(default_factory=dict, max_length=6)
    venue: str = Field(default="", max_length=100)
    public_venue: bool = Field(default=False, strict=True)


def vibe_out(db: Db, room, vibe: GroupVibe, uid: int, now):
    if vibe.status == "open" and aware(vibe.expires_at) <= now:
        return None
    view = {"id": vibe.id, "questions": vibe.questions, "status": vibe.status,
            "expires_at": aware(vibe.expires_at)}
    own = db.get(VibeAnswer, (vibe.id, uid))
    view["answered"] = own is not None
    if own:
        view["your_answers"] = own.choices
    if vibe.status == "revealed":
        rows = {row.user_id: row.choices for row in db.scalars(select(VibeAnswer).where(VibeAnswer.vibe_id == vibe.id))}
        if set(rows) != set(room.seats):
            raise unavailable()
        summary = []
        for index in range(5):
            counts = [sum(values[index] == i for values in rows.values()) for i in range(2)]
            summary.append({"counts": counts, "skipped": sum(values[index] is None for values in rows.values()),
                            "shared_choice": next((i for i, count in enumerate(counts) if count >= 2), None)})
        view["results"] = {"summary": summary, "participants": [
            {"id": key, "answers": rows[key]} for key in room.seats
        ]}
    return view


def plan_out(db: Db, plan: DatePlan, uid: int) -> dict:
    row = db.get(PlanRevision, (plan.id, plan.version)) if plan.version else None
    own = db.get(PlanPreference, (plan.id, uid))
    return {
        "id": plan.id, "version": plan.version, "status": plan.status, "saved": plan.saved,
        "shared_at": aware(plan.shared_at) if plan.shared_at else None,
        "proposal": row.proposal if row else None,
        "your_choices": own.choices if own else None,
        "approved_by_you": bool(row and db.get(PlanApproval, (plan.id, plan.version, uid))),
    }


@router.get("/activities")
def activities(gid: str, user: Verified, db: Db):
    read_scope(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    flags = availability(db, user.campus_id)
    vibe = db.scalar(select(GroupVibe).where(GroupVibe.group_id == gid).order_by(GroupVibe.created_at.desc()).limit(1))
    plan = db.scalar(select(DatePlan).where(DatePlan.live_key == gid))
    saved = db.scalars(select(DatePlan).where(DatePlan.group_id == gid, DatePlan.status == "agreed",
        DatePlan.saved.is_(True)).order_by(DatePlan.created_at.desc()).limit(12)).all()
    topics = {}
    for person in room.people.users.values():
        for value in set(public_attributes(person.profile).get("hobbies", [])[:6]):
            key = value.casefold()
            display, count = topics.get(key, (value, 0))
            topics[key] = (display, count + 1)
    personalized = [f"What got you interested in {label}?" for label, count in sorted(topics.values()) if count >= 2][:2]
    seed = int(gid[:8], 16) % len(STARTERS)
    return {"starters": personalized + list((STARTERS + STARTERS)[seed:seed + 6]),
            "icebreakers": list(STARTERS),
            "vibe": vibe_out(db, room, vibe, user.id, now) if vibe and flags["games"] else None,
            "plan": plan_out(db, plan, user.id) if plan and flags["date_planning"] else None,
            "menus": PLAN_MENUS if flags["date_planning"] else {},
            "saved": [plan_out(db, row, user.id) for row in saved] if flags["date_planning"] else []}


@router.post("/vibes", status_code=201, dependencies=[feature_gate("games")])
async def start_vibe(gid: str, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    existing = db.scalar(select(GroupVibe).where(GroupVibe.live_key == gid))
    if existing and aware(existing.expires_at) > now:
        return vibe_out(db, room, existing, user.id, now)
    if existing:
        db.delete(existing)
        db.flush()
    check_rate_limit(db, f"dd-vibes:{gid}", 4, 3600, commit=False)
    latest = db.scalar(select(GroupVibe.questions).where(GroupVibe.group_id == gid)
                       .order_by(GroupVibe.created_at.desc()).limit(1)) or []
    recent = {row["id"] for row in latest}
    candidates = [row for row in QUESTIONS if row[0] not in recent]
    questions = [{"id": key, "prompt": prompt, "options": [first, second]}
                 for key, prompt, first, second in SystemRandom().sample(candidates, 5)]
    row = GroupVibe(id=fresh_id(), group_id=gid, live_key=gid, questions=questions, status="open", created_at=now,
                    expires_at=now + timedelta(days=7))
    db.add(row)
    db.flush()
    result = vibe_out(db, room, row, user.id, now)
    db.commit()
    await signals(room.seats)
    return result


@router.put("/vibes/{vid}", dependencies=[feature_gate("games")])
async def answer_vibe(gid: str, vid: str, payload: VibeChoices, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    row = db.get(GroupVibe, vid) if OPAQUE.fullmatch(vid) else None
    if not row or row.group_id != gid or row.status == "open" and aware(row.expires_at) <= now:
        raise unavailable()
    prior = db.get(VibeAnswer, (vid, user.id))
    if prior:
        if prior.choices != payload.answers:
            raise conflict("You already submitted your choices.")
        return vibe_out(db, room, row, user.id, now)
    if row.status != "open":
        raise unavailable()
    db.add(VibeAnswer(vibe_id=vid, user_id=user.id, choices=payload.answers))
    db.flush()
    answered = set(db.scalars(select(VibeAnswer.user_id).where(VibeAnswer.vibe_id == vid)))
    changed = {user.id}
    if answered == set(room.seats):
        row.status, row.live_key = "revealed", None
        changed = set(room.seats)
        for uid in changed:
            notice(db, uid, "Your group Vibe Check is ready", f"vibe:{vid}", group=gid)
    result = vibe_out(db, room, row, user.id, now)
    db.commit()
    await signals(changed)
    return result


@router.delete("/vibes/{vid}", status_code=204)
async def cancel_vibe(gid: str, vid: str, user: Verified, db: Db):
    chat_write(db)
    room = group_view(db, gid, user, utcnow())
    row = db.get(GroupVibe, vid) if OPAQUE.fullmatch(vid) else None
    if not row or row.group_id != gid or row.status != "open":
        raise unavailable()
    db.delete(row)
    db.commit()
    await signals(room.seats, revoke=True)


@router.post("/plans", status_code=201, dependencies=[feature_gate("date_planning")])
async def start_plan(gid: str, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    existing = db.scalar(select(DatePlan).where(DatePlan.live_key == gid))
    if existing and existing.status != "agreed":
        return plan_out(db, existing, user.id)
    check_rate_limit(db, f"dd-plan:{gid}", 4, 3600, commit=False)
    if existing:
        existing.live_key = None
        db.flush()
    row = DatePlan(id=fresh_id(), group_id=gid, live_key=gid, status="collecting", created_at=now)
    db.add(row)
    db.flush()
    result = plan_out(db, row, user.id)
    db.commit()
    await signals(room.seats)
    return result


def update_plan(db: Db, room, row: DatePlan, proposal: dict) -> None:
    if row.version >= 99:
        raise conflict("This plan has reached its revision limit.")
    delete_notices(db, DoubleDateNotice.dedupe.like(f"plan:{row.id}:%"))
    db.execute(delete(PlanApproval).where(PlanApproval.plan_id == row.id))
    row.version += 1
    row.status, row.saved, row.shared_at = "proposed", False, None
    db.add(PlanRevision(plan_id=row.id, version=row.version, proposal=proposal))
    db.flush()
    for uid in room.seats:
        notice(db, uid, "Review the group date suggestion", f"plan:{row.id}:{row.version}", group=row.group_id)


def owned_plan(db: Db, pid: str, gid: str) -> DatePlan:
    row = db.get(DatePlan, pid) if OPAQUE.fullmatch(pid) else None
    if not row or row.group_id != gid or row.status == "cancelled":
        raise unavailable()
    return row


@router.put("/plans/{pid}/preferences", dependencies=[feature_gate("date_planning")])
async def set_plan_preferences(gid: str, pid: str, payload: PlanPreferences, user: Verified, db: Db):
    chat_write(db)
    room = group_view(db, gid, user, utcnow())
    row = owned_plan(db, pid, gid)
    if row.live_key != gid or row.status not in ("collecting", "proposed") or row.version != payload.version:
        raise conflict()
    choices = {key: value.model_dump() for key, value in payload.choices.items()}
    if choices.keys() != PLAN_MENUS.keys() or any(
        value["option"] not in PLAN_MENUS[key] or value["strict"] and value["option"] == "Flexible"
        for key, value in choices.items()
    ):
        raise HTTPException(422, "Choose an option in every category. Mark a specific option as firm.")
    existing = db.get(PlanPreference, (pid, user.id))
    if existing and existing.choices == choices:
        return plan_out(db, row, user.id)
    check_rate_limit(db, f"dd-plan-change:{user.id}", 20, 3600, commit=False)
    db.merge(PlanPreference(plan_id=pid, user_id=user.id, choices=choices))
    db.flush()
    submitted = {response.user_id: response.choices for response in db.scalars(
        select(PlanPreference).where(PlanPreference.plan_id == pid),
    )}
    ready = set(submitted) == set(room.seats)
    if ready:
        update_plan(db, room, row, {"categories": date_options(list(submitted.values())), "venue": ""})
    result = plan_out(db, row, user.id)
    db.commit()
    await signals(room.seats if ready else (user.id,), revoke=ready)
    return result


@router.post("/plans/{pid}/actions")
async def plan_action(gid: str, pid: str, payload: PlanAction, user: Verified, db: Db):
    chat_write(db)
    flags = availability(db, user.campus_id)
    if payload.action != "cancel":
        require(flags, "date_planning", "double_dates")
    now = utcnow()
    room = group_view(db, gid, user, now)
    row = owned_plan(db, pid, gid)
    if row.version != payload.version:
        raise conflict()
    current = db.get(PlanRevision, (row.id, row.version))
    verb = payload.action
    check_rate_limit(db, f"dd-plan-action:{user.id}", 35, 3600, commit=False)
    shared_update = True
    if verb == "cancel":
        row.status, row.live_key, row.shared_at, row.saved = "cancelled", None, None, False
        delete_notices(db, DoubleDateNotice.dedupe.like(f"plan:{pid}:%"))
        db.execute(delete(PlanPreference).where(PlanPreference.plan_id == pid))
        db.execute(delete(PlanRevision).where(PlanRevision.plan_id == pid))
        result = {"id": row.id, "status": "cancelled"}
        db.commit()
        await signals(room.seats, revoke=True)
        return result
    if not current or verb in ("approve", "withdraw", "revise") and row.live_key != gid:
        raise conflict()
    categories = current.proposal["categories"]
    if verb == "revise":
        if not payload.choices or payload.choices.keys() != PLAN_MENUS.keys():
            raise HTTPException(422, "Choose a supported option for every category.")
        if any(option not in categories[key]["alternatives"] for key, option in payload.choices.items()):
            raise conflict("Resolve conflicting firm preferences before proposing a plan.")
        venue = clean_text(payload.venue, public_plan=True)
        if venue and not payload.public_venue:
            raise HTTPException(422, "Confirm the venue is a public meeting place.")
        proposal = {"categories": {key: {**value, "suggestion": payload.choices[key]} for key, value in categories.items()},
                    "venue": venue}
        if current.proposal != proposal:
            update_plan(db, room, row, proposal)
    elif verb in ("approve", "withdraw"):
        if verb == "approve" and row.status == "agreed":
            return plan_out(db, row, user.id)
        if row.status != "proposed":
            raise conflict()
        if any(value["firm_conflict"] for value in categories.values()):
            raise conflict("Update conflicting firm preferences before approving.")
        shared_update = False
        if verb == "withdraw":
            existing = db.get(PlanApproval, (pid, row.version, user.id))
            if existing:
                db.delete(existing)
        else:
            db.merge(PlanApproval(plan_id=pid, version=row.version, user_id=user.id))
            db.flush()
            votes = set(db.scalars(select(PlanApproval.user_id).where(
                PlanApproval.plan_id == pid, PlanApproval.version == row.version,
            )))
            if votes == set(room.seats):
                row.status = "agreed"
                shared_update = True
                delete_notices(db, DoubleDateNotice.dedupe.like(f"plan:{pid}:%"))
                for uid in room.seats:
                    notice(db, uid, "All four approved the group date plan", f"plan:{pid}:agreed:{row.version}", group=gid)
    elif row.status != "agreed":
        raise conflict("All four participants need to approve the same plan first.")
    else:
        row.saved = True
        if verb == "share" and not row.shared_at:
            row.shared_at = now
    db.flush()
    result = plan_out(db, row, user.id)
    db.commit()
    await signals(room.seats if shared_update else (user.id,), revoke=verb == "revise")
    return result
