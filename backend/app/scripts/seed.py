from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.database import Base, SessionLocal, engine
from app.models import (
    Activity,
    ActivityParticipant,
    Campus,
    Match,
    Message,
    Notification,
    Profile,
    Report,
    SecretCrush,
    Swipe,
    User,
)
from app.security.passwords import hash_password
from app.services.media import media_service

DEMO_PASSWORD = "AfterClass@2026"


def seed_database(db: Session) -> None:
    """Idempotently seed SRM KTR, secondary campuses, demo students, hangouts, and sample data."""
    if db.query(Campus).count() > 0:
        return

    srm_ktr = Campus(
        slug="srm-ktr",
        name="SRM Institute of Science and Technology, Kattankulathur",
        short_name="SRM KTR",
        email_domain="srmist.edu.in",
        city="Chennai",
        country="India",
        spots_json=[
            "Java Green",
            "University Building (UB)",
            "Tech Park",
            "Estancia",
            "Potheri Gate",
            "Belmont",
            "TP Ganesan Auditorium",
        ],
        is_active=True,
    )
    srm_rmp = Campus(
        slug="srm-rmp",
        name="SRM Institute of Science and Technology, Ramapuram",
        short_name="SRM Ramapuram",
        email_domain="srmist.edu.in",
        city="Chennai",
        country="India",
        spots_json=["Main Block", "Admin Lawn", "Ramapuram Cafe"],
        is_active=True,
    )
    iitm = Campus(
        slug="iitm",
        name="Indian Institute of Technology Madras",
        short_name="IIT Madras",
        email_domain="smail.iitm.ac.in",
        city="Chennai",
        country="India",
        spots_json=["Himalaya Mess", "CCD", "OAT", "SAC"],
        is_active=True,
    )
    db.add_all([srm_ktr, srm_rmp, iitm])
    db.flush()

    pw_hash = hash_password(DEMO_PASSWORD)

    demo_students = [
        {
            "email": "aarav.cse@srmist.edu.in",
            "handle": "aarav.cse",
            "display_name": "Aarav Sharma",
            "gender": "man",
            "interested_in": ["woman", "non_binary"],
            "department": "Computer Science & Engineering",
            "degree_level": "B.Tech",
            "graduation_year": 2027,
            "birth_date": date(2005, 4, 14),
            "intent": "dating",
            "bio": "Building side projects at Tech Park, surviving on filter coffee at Java, and always down for late-night indie playlists.",
            "prompts": [
                {"question": "My ideal AfterClass evening on campus", "answer": "Iced coffee at Java Green followed by a walk past UB when the breeze kicks in."},
                {"question": "Unpopular SRM opinion", "answer": "8 AM labs should legally count as extreme sports."},
            ],
            "interests": ["Indie Music", "Filter Coffee", "Hackathons", "Photography", "Badminton"],
            "personality": {"social_energy": 4, "spontaneity": 4, "night_owl": 5, "deep_talk": 4, "adventure": 4},
            "avatar": ("aarav", "AS", "#E11D48", "#FB7185"),
            "is_admin": True,
            "is_incognito": False,
        },
        {
            "email": "ananya.ece@srmist.edu.in",
            "handle": "ananya.ece",
            "display_name": "Ananya Iyer",
            "gender": "woman",
            "interested_in": ["man"],
            "department": "Electronics & Communication",
            "degree_level": "B.Tech",
            "graduation_year": 2027,
            "birth_date": date(2005, 8, 22),
            "intent": "dating",
            "bio": "Robotics club lead by day, acoustic guitar & sunset walks near Estancia by evening.",
            "prompts": [
                {"question": "Green flag I look for", "answer": "You actually listen and remember small details."},
                {"question": "Two truths and a lie", "answer": "Built a drone, hate Maggi, once got lost inside UB."},
            ],
            "interests": ["Robotics", "Indie Music", "Guitar", "Filter Coffee", "Stargazing"],
            "personality": {"social_energy": 3, "spontaneity": 4, "night_owl": 4, "deep_talk": 5, "adventure": 4},
            "avatar": ("ananya", "AI", "#7C3AED", "#A78BFA"),
            "is_admin": False,
            "is_incognito": False,
        },
        {
            "email": "meera.arch@srmist.edu.in",
            "handle": "meera.arch",
            "display_name": "Meera Nair",
            "gender": "woman",
            "interested_in": ["man", "woman"],
            "department": "Architecture",
            "degree_level": "B.Arch",
            "graduation_year": 2026,
            "birth_date": date(2004, 11, 3),
            "intent": "open_to_anything",
            "bio": "Sketchbooks, Mahabalipuram sunrise rides, and way too many opinions on brutalist buildings.",
            "prompts": [
                {"question": "Best spot on campus", "answer": "The quiet steps behind the Architecture block at 5:30 PM."},
            ],
            "interests": ["Sketching", "Photography", "Road Trips", "Filter Coffee", "Cinema"],
            "personality": {"social_energy": 3, "spontaneity": 5, "night_owl": 4, "deep_talk": 5, "adventure": 5},
            "avatar": ("meera", "MN", "#0F766E", "#2DD4BF"),
            "is_admin": False,
            "is_incognito": False,
        },
        {
            "email": "rohan.ai@srmist.edu.in",
            "handle": "rohan.ai",
            "display_name": "Rohan Kulkarni",
            "gender": "man",
            "interested_in": ["woman"],
            "department": "Artificial Intelligence",
            "degree_level": "B.Tech",
            "graduation_year": 2026,
            "birth_date": date(2004, 6, 19),
            "intent": "friends",
            "bio": "ML researcher, badminton addict, and always looking for people to try new South Indian spots in Tambaram.",
            "prompts": [
                {"question": "I'm looking for someone who", "answer": "Can rally past 15 shots in badminton without giving up."},
            ],
            "interests": ["Badminton", "Hackathons", "AI/ML", "Chess", "Foodie"],
            "personality": {"social_energy": 4, "spontaneity": 3, "night_owl": 3, "deep_talk": 4, "adventure": 3},
            "avatar": ("rohan", "RK", "#2563EB", "#60A5FA"),
            "is_admin": False,
            "is_incognito": False,
        },
        {
            "email": "diya.mba@srmist.edu.in",
            "handle": "diya.mba",
            "display_name": "Diya Menon",
            "gender": "woman",
            "interested_in": ["man"],
            "department": "School of Management",
            "degree_level": "MBA",
            "graduation_year": 2026,
            "birth_date": date(2002, 2, 11),
            "intent": "dating",
            "bio": "Product strategy nerd, bookworm, and weekend beach runner. Looking for genuine conversations beyond small talk.",
            "prompts": [
                {"question": "My love language", "answer": "Sending memes at 1 AM and bringing snacks before exams."},
            ],
            "interests": ["Reading", "Running", "Startups", "Podcasts", "Yoga"],
            "personality": {"social_energy": 4, "spontaneity": 3, "night_owl": 2, "deep_talk": 5, "adventure": 4},
            "avatar": ("diya", "DM", "#DB2777", "#F472B6"),
            "is_admin": False,
            "is_incognito": False,
        },
        {
            "email": "kabir.biotech@srmist.edu.in",
            "handle": "kabir.biotech",
            "display_name": "Kabir Verma",
            "gender": "man",
            "interested_in": ["woman", "non_binary"],
            "department": "Biotechnology",
            "degree_level": "B.Tech",
            "graduation_year": 2027,
            "birth_date": date(2005, 9, 28),
            "intent": "activity_partner",
            "bio": "Lab coats by morning, jamming in the music room by night. Always up for football or open mics.",
            "prompts": [
                {"question": "You should message me if", "answer": "You want a partner for Milan cultural prep or midnight chai."},
            ],
            "interests": ["Music", "Football", "Chai", "Open Mic", "Gaming"],
            "personality": {"social_energy": 5, "spontaneity": 5, "night_owl": 4, "deep_talk": 3, "adventure": 5},
            "avatar": ("kabir", "KV", "#D97706", "#FBBF24"),
            "is_admin": False,
            "is_incognito": False,
        },
        {
            "email": "tara.design@srmist.edu.in",
            "handle": "tara.design",
            "display_name": "Tara Krishnan",
            "gender": "woman",
            "interested_in": ["man"],
            "department": "Visual Communication",
            "degree_level": "B.Sc",
            "graduation_year": 2027,
            "birth_date": date(2005, 1, 17),
            "intent": "dating",
            "bio": "Film photography, quiet corners at the library, and curated Spotify blends. Incognito unless we vibe.",
            "prompts": [
                {"question": "Best weekend plan", "answer": "Thrift shopping in T. Nagar + cold brew."},
            ],
            "interests": ["Photography", "Indie Music", "Cinema", "Filter Coffee", "Design"],
            "personality": {"social_energy": 2, "spontaneity": 3, "night_owl": 4, "deep_talk": 5, "adventure": 3},
            "avatar": ("tara", "TK", "#4F46E5", "#818CF8"),
            "is_admin": False,
            "is_incognito": True,
        },
        {
            "email": "vikram.mech@srmist.edu.in",
            "handle": "vikram.mech",
            "display_name": "Vikramaditya Rao",
            "gender": "man",
            "interested_in": ["woman"],
            "department": "Mechanical Engineering",
            "degree_level": "B.Tech",
            "graduation_year": 2026,
            "birth_date": date(2004, 3, 9),
            "intent": "open_to_anything",
            "bio": "Formula SAE team, late-night rides to ECR, and making the best dosa in hostel.",
            "prompts": [
                {"question": "Ask me about", "answer": "Our electric race car build or the best biryani near Potheri."},
            ],
            "interests": ["Motorsports", "Road Trips", "Foodie", "Fitness", "Photography"],
            "personality": {"social_energy": 4, "spontaneity": 4, "night_owl": 3, "deep_talk": 3, "adventure": 5},
            "avatar": ("vikram", "VR", "#059669", "#34D399"),
            "is_admin": False,
            "is_incognito": False,
        },
    ]

    users_by_handle: dict[str, User] = {}
    for s in demo_students:
        user = User(
            email=s["email"],
            password_hash=pw_hash,
            campus_id=srm_ktr.id,
            is_verified=True,
            is_admin=s["is_admin"],
            is_active=True,
            birth_date=s["birth_date"],
            age_verified_18_plus=True,
        )
        db.add(user)
        db.flush()

        photo = media_service.generate_demo_avatar(*s["avatar"])
        profile = Profile(
            user_id=user.id,
            handle=s["handle"],
            display_name=s["display_name"],
            gender=s["gender"],
            interested_in_json=s["interested_in"],
            department=s["department"],
            degree_level=s["degree_level"],
            graduation_year=s["graduation_year"],
            bio=s["bio"],
            intent=s["intent"],
            prompts_json=s["prompts"],
            interests_json=s["interests"],
            personality_json=s["personality"],
            photos_json=[photo],
            is_incognito=s["is_incognito"],
            show_department=True,
        )
        db.add(profile)
        users_by_handle[s["handle"]] = user

    db.flush()

    aarav = users_by_handle["aarav.cse"]
    ananya = users_by_handle["ananya.ece"]
    meera = users_by_handle["meera.arch"]
    tara = users_by_handle["tara.design"]
    rohan = users_by_handle["rohan.ai"]
    kabir = users_by_handle["kabir.biotech"]

    # Ananya & Tara already liked Aarav (Tara is incognito, so she's visible to Aarav!)
    db.add(Swipe(from_user_id=ananya.id, to_user_id=aarav.id, action="super_note", note="Saw your Java Green prompt — iced filter coffee sometime?"))
    db.add(Swipe(from_user_id=tara.id, to_user_id=aarav.id, action="like"))

    # Ananya also added Aarav as a Secret Crush -> adding @ananya.ece triggers instant Mutual Reveal!
    db.add(SecretCrush(user_id=ananya.id, target_handle="aarav.cse", target_user_id=aarav.id))

    # Pre-existing match & conversation between Aarav and Meera
    db.add(Swipe(from_user_id=aarav.id, to_user_id=meera.id, action="like"))
    db.add(Swipe(from_user_id=meera.id, to_user_id=aarav.id, action="like"))
    u1, u2 = sorted([aarav.id, meera.id])
    match = Match(user1_id=u1, user2_id=u2, origin="swipe", compatibility_score=91, is_active=True)
    db.add(match)
    db.flush()

    db.add_all([
        Message(match_id=match.id, sender_id=meera.id, content="Hey Aarav! Loved your 8 AM lab hot take haha.", message_type="text", is_read=True),
        Message(match_id=match.id, sender_id=aarav.id, content="Haha it's pure survival at this point. How's studio going?", message_type="text", is_read=True),
        Message(match_id=match.id, sender_id=meera.id, content="Surviving on cold coffee! Are you heading to Java Green after 4?", message_type="text", is_read=False),
    ])

    # Campus Activities / Hangouts
    now = datetime.now(timezone.utc)
    act1 = Activity(
        creator_id=meera.id,
        campus_id=srm_ktr.id,
        title="Filter Coffee & Portfolio Critique",
        description="Bringing sketchbooks and Figma prototypes to Java Green. Come hang out, share ideas, or just grab coffee.",
        category="coffee",
        spot="Java Green",
        scheduled_for=now + timedelta(hours=5),
        max_participants=5,
        status="open",
    )
    act2 = Activity(
        creator_id=rohan.id,
        campus_id=srm_ktr.id,
        title="Badminton Doubles — Tech Park Courts",
        description="Need 2 more players for casual doubles. Intermediate level, shuttles on me.",
        category="sports",
        spot="Tech Park",
        scheduled_for=now + timedelta(days=1, hours=2),
        max_participants=4,
        status="open",
    )
    act3 = Activity(
        creator_id=kabir.id,
        campus_id=srm_ktr.id,
        title="Acoustic Jam & Midnight Maggi",
        description="Bringing a guitar near Estancia lawns. Sing, vibe, or just listen.",
        category="music",
        spot="Estancia",
        scheduled_for=now + timedelta(days=1, hours=6),
        max_participants=8,
        status="open",
    )
    act4 = Activity(
        creator_id=aarav.id,
        campus_id=srm_ktr.id,
        title="Hackathon Team Brainstorm",
        description="Looking for a UI/UX designer and backend dev for next weekend's campus hackathon.",
        category="study",
        spot="University Building (UB)",
        scheduled_for=now + timedelta(days=2),
        max_participants=4,
        status="open",
    )
    db.add_all([act1, act2, act3, act4])
    db.flush()

    db.add_all([
        ActivityParticipant(activity_id=act1.id, user_id=meera.id, status="joined"),
        ActivityParticipant(activity_id=act2.id, user_id=rohan.id, status="joined"),
        ActivityParticipant(activity_id=act3.id, user_id=kabir.id, status="joined"),
        ActivityParticipant(activity_id=act4.id, user_id=aarav.id, status="joined"),
    ])

    # Sample notification for Aarav
    db.add(
        Notification(
            user_id=aarav.id,
            type="match",
            title="New message from Meera Nair",
            body="Surviving on cold coffee! Are you heading to Java Green after 4?",
            link=f"/chat/{match.id}",
            is_read=False,
        )
    )

    # Sample pending report for Admin Dashboard
    db.add(
        Report(
            reporter_id=rohan.id,
            reported_user_id=users_by_handle["vikram.mech"].id,
            category="spam",
            details="Test moderation queue entry: promotional club link posted in bio.",
            status="pending",
        )
    )

    db.commit()


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        print("AfterClass database seeded successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
