import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import AdminAuditLog, Campus, User
from app.models.feature_flags import FeatureOverride
from app.security.deps import get_current_admin_user, get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.chat import chat_write
from app.services.features import FEATURES, PRESETS, availability, configurations, effective
from app.websocket.manager import ws_manager

router = APIRouter(tags=["feature management"])


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope_id: int = Field(ge=0, le=2**31 - 1, strict=True)
    changes: dict[str, StrictBool | None] = Field(default_factory=dict, max_length=len(FEATURES))
    preset: str | None = Field(default=None, max_length=32)


def operator(user: User) -> bool:
    return user.email.casefold() in {part.strip().casefold() for part in settings.FEATURE_FLAG_OPERATOR_EMAILS.split(",")}


def check_scope(db: Session, admin: User, scope: int) -> None:
    if scope != admin.campus_id and not operator(admin):
        raise HTTPException(403, "You can manage features for your own campus.")
    if scope and db.get(Campus, scope) is None:
        raise HTTPException(404, "Campus not found.")


@router.get("/features")
def account_features(user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    return availability(db, user.campus_id)


@router.get("/admin/features")
def management(scope_id: int | None = Query(default=None, ge=0, le=2**31 - 1),
               admin: User = Depends(get_current_admin_user), db: Session = Depends(get_db)):
    scope = admin.campus_id if scope_id is None else scope_id
    check_scope(db, admin, scope)
    global_flags, campus_flags = configurations(db, scope)
    campuses = db.query(Campus.id, Campus.short_name).order_by(Campus.short_name)
    if not operator(admin):
        campuses = campuses.filter(Campus.id == admin.campus_id)
    history = db.query(AdminAuditLog).filter_by(target_type="feature_flags", target_id=scope).order_by(
        AdminAuditLog.id.desc()).limit(50)
    return {
        "scope_id": scope, "can_manage_global": operator(admin),
        "campuses": [{"id": row.id, "name": row.short_name} for row in campuses],
        "features": [{"key": key, "label": label, "dependencies": deps} for key, (label, deps) in FEATURES.items()],
        "global_flags": effective(global_flags), "overrides": campus_flags if scope else global_flags,
        "enabled": effective(global_flags | campus_flags), "presets": PRESETS,
        "history": [{"id": row.id, "admin_id": row.admin_id, "created_at": row.created_at,
                     **json.loads(row.details)} for row in history],
    }


@router.put("/admin/features")
async def update(payload: Update, admin: User = Depends(get_current_admin_user), db: Session = Depends(get_db)):
    scope = payload.scope_id
    check_scope(db, admin, scope)
    if payload.preset is not None:
        if payload.preset not in PRESETS or payload.changes:
            raise HTTPException(422, "Choose one preset or supply individual changes.")
        changes = PRESETS[payload.preset]
    else:
        changes = payload.changes
    if not changes or changes.keys() - FEATURES.keys():
        raise HTTPException(422, "Select supported release features.")

    db.rollback()
    chat_write(db)
    check_scope(db, admin, scope)
    check_rate_limit(db, f"feature-management:{admin.id}", max_requests=60, commit=False)
    global_flags, campus_flags = configurations(db, scope)
    before = campus_flags if scope else global_flags
    after = {key: value for key, value in (before | changes).items() if value is not None}
    resolved = effective(global_flags | after if scope else after)
    missing = [key for key, enabled in changes.items() if enabled is True and not resolved[key]]
    if missing:
        raise HTTPException(422, "Enable dependencies first for: " + ", ".join(FEATURES[key][0] for key in missing))

    edited = {key: {"before": before.get(key), "after": after.get(key)} for key in changes
              if before.get(key) != after.get(key)}
    for key in edited:
        row = db.get(FeatureOverride, (scope, key))
        if key in after:
            if row:
                row.enabled = after[key]
            else:
                db.add(FeatureOverride(scope_id=scope, feature=key, enabled=after[key]))
        elif row:
            db.delete(row)
    if edited:
        db.add(AdminAuditLog(admin_id=admin.id, action="feature_update", target_type="feature_flags",
                             target_id=scope, details=json.dumps({"preset": payload.preset, "changes": edited})))
    db.commit()
    if edited:
        await ws_manager.refresh_features(scope)
    return {"enabled": resolved}
