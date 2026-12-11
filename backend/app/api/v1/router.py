from fastapi import APIRouter
from fastapi.routing import APIRoute

from app.api.v1 import (
    activities,
    admin,
    auth,
    blind_match,
    campus_hub,
    campuses,
    discovery,
    double_date_activities,
    double_date_groups,
    double_date_media,
    double_dates,
    experiences,
    features,
    games,
    matches,
    moments,
    notifications,
    profile,
    safety,
    secret_crush,
)
from app.services.features import feature_gate

api_router = APIRouter(prefix="/api/v1")


def include_optional(router: APIRouter, key: str):
    # Evidence reports and participant exits remain available under their own authorization.
    gate = feature_gate(key)
    for route in router.routes:
        if (isinstance(route, APIRoute) and not route.path.endswith(("/report", "/leave", "/block"))
                and route.name not in {"leave_pair", "leave_group", "cancel_vibe", "plan_action"}):
            route.dependencies.insert(0, gate)
    api_router.include_router(router)


api_router.include_router(campuses.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(discovery.router)
api_router.include_router(secret_crush.router)
include_optional(blind_match.router, "blind_match")
include_optional(activities.router, "hangouts")
api_router.include_router(campus_hub.router)
api_router.include_router(matches.router)
api_router.include_router(games.router)
include_optional(double_dates.router, "double_dates")
include_optional(double_date_groups.router, "double_dates")
include_optional(double_date_activities.router, "double_dates")
include_optional(double_date_media.router, "double_dates")
include_optional(moments.router, "campus_moments")
api_router.include_router(experiences.router)
api_router.include_router(notifications.router)
api_router.include_router(safety.router)
api_router.include_router(admin.router)
api_router.include_router(features.router)
