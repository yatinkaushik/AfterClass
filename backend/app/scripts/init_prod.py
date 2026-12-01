"""Clean production database initialization without fictional demo data.

Usage:
    python -m app.scripts.init_prod --campus-slug campus-demo --campus-name "Example University" --email-domain campus.example --admin-email operator@campus.example
Password is read from AFTERCLASS_INIT_ADMIN_PASSWORD or prompted interactively.
"""

import argparse
from datetime import date
from getpass import getpass
import os
from sqlalchemy.orm import Session

from app.core.config import settings, validate_production_settings
from app.core.database import Base, SessionLocal, engine
from app.models import Campus, Profile, User
from app.security.passwords import hash_password


DEFAULT_SRM_SPOTS = [
    "Java Green",
    "Tech Park Lobby",
    "University Building Canteen",
    "Central Library Lawn",
    "Clock Tower",
    "Estancia Gate",
    "Main Auditorium Steps",
]


def initialize_production(
    db: Session,
    *,
    campus_slug: str,
    campus_name: str,
    campus_short: str,
    email_domain: str,
    city: str,
    admin_email: str | None = None,
    admin_handle: str = "campus.admin",
    admin_name: str = "Campus Moderator",
    admin_birth_date: date = date(2000, 1, 1),
    admin_password: str | None = None,
) -> dict:
    campus = db.query(Campus).filter(Campus.slug == campus_slug).first()
    created_campus = False
    if not campus:
        campus = Campus(
            slug=campus_slug.strip().lower(),
            name=campus_name.strip(),
            short_name=campus_short.strip(),
            email_domain=email_domain.strip().lower(),
            city=city.strip(),
            country="India",
            spots_json=DEFAULT_SRM_SPOTS if campus_slug == "srm-ktr" else ["Main Gate", "Library"],
            is_active=True,
        )
        db.add(campus)
        db.flush()
        created_campus = True

    created_admin = False
    if admin_email:
        normalized_email = admin_email.strip().lower()
        existing = db.query(User).filter(User.email == normalized_email).first()
        if not existing:
            if not admin_password or len(admin_password) < 12:
                raise ValueError("Initial admin password must be at least 12 characters.")
            user = User(
                email=normalized_email,
                password_hash=hash_password(admin_password),
                campus_id=campus.id,
                is_verified=True,
                is_admin=True,
                is_active=True,
                birth_date=admin_birth_date,
                age_verified_18_plus=True,
            )
            db.add(user)
            db.flush()
            db.add(
                Profile(
                    user_id=user.id,
                    handle=admin_handle.strip().lower(),
                    display_name=admin_name.strip(),
                    gender="prefer_not_to_say",
                    interested_in_json=[],
                    department="Administration",
                    degree_level="Staff",
                    graduation_year=2027,
                    bio="Campus moderation & safety administrator.",
                    intent="friends",
                    is_incognito=True,
                    is_paused=True,
                    onboarding_completed=True,
                )
            )
            created_admin = True

    db.commit()
    return {"created_campus": created_campus, "created_admin": created_admin, "campus_slug": campus.slug}


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize clean AfterClass production database.")
    parser.add_argument("--campus-slug", default="srm-ktr")
    parser.add_argument("--campus-name", default="SRM Institute of Science and Technology, Kattankulathur")
    parser.add_argument("--campus-short", default="SRM KTR")
    parser.add_argument("--email-domain", default="srmist.edu.in")
    parser.add_argument("--city", default="Kattankulathur")
    parser.add_argument("--admin-email", default=None)
    parser.add_argument("--admin-handle", default="campus.admin")
    parser.add_argument("--admin-name", default="Campus Moderator")
    parser.add_argument("--skip-prod-check", action="store_true")
    args = parser.parse_args()

    if not args.skip_prod_check and settings.is_production:
        validate_production_settings(settings)

    if not settings.is_production:
        Base.metadata.create_all(bind=engine)
    password = None
    if args.admin_email:
        password = os.environ.get("AFTERCLASS_INIT_ADMIN_PASSWORD") or getpass("Initial admin password (min 12 chars): ")

    db = SessionLocal()
    try:
        result = initialize_production(
            db,
            campus_slug=args.campus_slug,
            campus_name=args.campus_name,
            campus_short=args.campus_short,
            email_domain=args.email_domain,
            city=args.city,
            admin_email=args.admin_email,
            admin_handle=args.admin_handle,
            admin_name=args.admin_name,
            admin_password=password,
        )
        print(f"Initialization complete: {result}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
