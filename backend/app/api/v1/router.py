from fastapi import APIRouter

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
    games,
    matches,
    moments,
    notifications,
    profile,
    safety,
    secret_crush,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(campuses.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(discovery.router)
api_router.include_router(secret_crush.router)
api_router.include_router(blind_match.router)
api_router.include_router(activities.router)
api_router.include_router(campus_hub.router)
api_router.include_router(matches.router)
api_router.include_router(games.router)
api_router.include_router(double_dates.router)
api_router.include_router(double_date_groups.router)
api_router.include_router(double_date_activities.router)
api_router.include_router(double_date_media.router)
api_router.include_router(moments.router)
api_router.include_router(experiences.router)
api_router.include_router(notifications.router)
api_router.include_router(safety.router)
api_router.include_router(admin.router)
