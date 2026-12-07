import argparse
from uuid import uuid4
from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.config import settings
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
from app.models.chat import ChatPreferences, ConversationSettings, MessageReaction
from app.scripts.seed_campus_hub import seed_campus_hub
from app.services.media import media_service

DEMO_PASSWORD = "AfterClass@2026"
DEMO_EMAIL_DOMAIN = "demo.afterclass.example"
LEGACY_DEMO_EMAIL_DOMAIN = "srmist.edu.in"

# 8 core detailed profiles + 26 additional diverse fictional SRM KTR profiles = 34 total
CORE_STUDENTS = [
    {
        "email": "aarav.cse@demo.afterclass.example",
        "handle": "aarav.cse",
        "display_name": "Aarav Sharma",
        "pronouns": "he/him",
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
        "music": {"artists": ["Prateek Kuhad", "The Local Train", "Tame Impala"], "genres": ["Indie", "Alt Rock"], "anthem": "Kho Gaye Hum Kahan"},
        "personality": {"social_energy": 4, "spontaneity": 4, "night_owl": 5, "deep_talk": 4, "adventure": 4},
        "avatar": ("aarav", "AS", "#2D1B3D", "#F45B87", "#D99B78", "#1F182B", "#F45B87", "short", False),
        "is_admin": True,
        "is_incognito": False,
        "photo_verified": True,
    },
    {
        "email": "ananya.ece@demo.afterclass.example",
        "handle": "ananya.ece",
        "display_name": "Ananya Iyer",
        "pronouns": "she/her",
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
        "music": {"artists": ["Prateek Kuhad", "Anuv Jain", "Phoebe Bridgers"], "genres": ["Indie Folk", "Acoustic"], "anthem": "Alag Aasmaan"},
        "personality": {"social_energy": 3, "spontaneity": 4, "night_owl": 4, "deep_talk": 5, "adventure": 4},
        "avatar": ("ananya", "AI", "#27183E", "#B5A0F5", "#C98B6B", "#1A1423", "#B5A0F5", "long", True),
        "is_admin": False,
        "is_incognito": False,
        "photo_verified": True,
    },
    {
        "email": "meera.arch@demo.afterclass.example",
        "handle": "meera.arch",
        "display_name": "Meera Nair",
        "pronouns": "she/her",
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
        "music": {"artists": ["Cigarettes After Sex", "A.R. Rahman", "Tame Impala"], "genres": ["Dream Pop", "Soundtrack"], "anthem": "Kun Faya Kun"},
        "personality": {"social_energy": 3, "spontaneity": 5, "night_owl": 4, "deep_talk": 5, "adventure": 5},
        "avatar": ("meera", "MN", "#163038", "#4ECDC4", "#B87A5B", "#1E1624", "#4ECDC4", "wavy", False),
        "is_admin": False,
        "is_incognito": False,
        "photo_verified": True,
    },
    {
        "email": "rohan.ai@demo.afterclass.example",
        "handle": "rohan.ai",
        "display_name": "Rohan Kulkarni",
        "pronouns": "he/him",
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
        "music": {"artists": ["The Weeknd", "Fred again.."], "genres": ["Electronic", "R&B"], "anthem": "Delilah"},
        "personality": {"social_energy": 4, "spontaneity": 3, "night_owl": 3, "deep_talk": 4, "adventure": 3},
        "avatar": ("rohan", "RK", "#1B2845", "#60A5FA", "#D69775", "#1F182B", "#3B82F6", "short", True),
        "is_admin": False,
        "is_incognito": False,
        "photo_verified": False,
    },
    {
        "email": "diya.mba@demo.afterclass.example",
        "handle": "diya.mba",
        "display_name": "Diya Menon",
        "pronouns": "she/her",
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
        "music": {"artists": ["Taylor Swift", "Dua Lipa"], "genres": ["Pop"], "anthem": "Cruel Summer"},
        "personality": {"social_energy": 4, "spontaneity": 3, "night_owl": 2, "deep_talk": 5, "adventure": 4},
        "avatar": ("diya", "DM", "#3B1B36", "#F472B6", "#E2AC8E", "#24192C", "#EC4899", "long", False),
        "is_admin": False,
        "is_incognito": False,
        "photo_verified": True,
    },
    {
        "email": "kabir.biotech@demo.afterclass.example",
        "handle": "kabir.biotech",
        "display_name": "Kabir Verma",
        "pronouns": "he/him",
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
        "music": {"artists": ["The Local Train", "Linkin Park"], "genres": ["Rock", "Hindi Indie"], "anthem": "Choo Lo"},
        "personality": {"social_energy": 5, "spontaneity": 5, "night_owl": 4, "deep_talk": 3, "adventure": 5},
        "avatar": ("kabir", "KV", "#3A2514", "#FBBF24", "#C88A65", "#1C1420", "#F59E0B", "curly", False),
        "is_admin": False,
        "is_incognito": False,
        "photo_verified": False,
    },
    {
        "email": "tara.design@demo.afterclass.example",
        "handle": "tara.design",
        "display_name": "Tara Krishnan",
        "pronouns": "she/her",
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
        "music": {"artists": ["Mitski", "Prateek Kuhad", "Laufey"], "genres": ["Indie", "Jazz Pop"], "anthem": "From The Start"},
        "personality": {"social_energy": 2, "spontaneity": 3, "night_owl": 4, "deep_talk": 5, "adventure": 3},
        "avatar": ("tara", "TK", "#231E46", "#818CF8", "#B67858", "#171122", "#6366F1", "wavy", True),
        "is_admin": False,
        "is_incognito": True,
        "photo_verified": True,
    },
    {
        "email": "vikram.mech@demo.afterclass.example",
        "handle": "vikram.mech",
        "display_name": "Vikramaditya Rao",
        "pronouns": "he/him",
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
        "music": {"artists": ["A.R. Rahman", "Arctic Monkeys"], "genres": ["Alt Rock", "Tamil Indie"], "anthem": "Do I Wanna Know"},
        "personality": {"social_energy": 4, "spontaneity": 4, "night_owl": 3, "deep_talk": 3, "adventure": 5},
        "avatar": ("vikram", "VR", "#14352B", "#34D399", "#CE9270", "#1E1725", "#10B981", "short", False),
        "is_admin": False,
        "is_incognito": False,
        "photo_verified": False,
    },
]

EXTRA_PROFILES = [
    ("riya.ds", "Riya Kapoor", "she/her", "woman", ["man"], "Data Science", "B.Tech", 2027, date(2005, 7, 12), "dating", "Turning messy datasets into clean stories. Chai over coffee, always.", ["Data Viz", "Chai", "Reading", "Badminton"], ["Anuv Jain", "Coldplay"], "wavy", False, "#331A38", "#E879F9", "#E5B293", "#E879F9"),
    ("ishaan.cse", "Ishaan Malhotra", "he/him", "man", ["woman"], "Computer Science & Engineering", "B.Tech", 2026, date(2004, 9, 4), "dating", "Open-source contributor, table tennis regular, and chronic night owl.", ["Open Source", "Table Tennis", "Sci-Fi", "Filter Coffee"], ["Tame Impala", "Daft Punk"], "short", True, "#18283A", "#38BDF8", "#D79976", "#38BDF8"),
    ("sana.law", "Sana Siddiqui", "she/her", "woman", ["man", "woman"], "School of Law", "BA LLB", 2029, date(2005, 2, 18), "open_to_anything", "Moot court arguer who secretly cries at Pixar movies.", ["Debate", "Cinema", "Poetry", "Filter Coffee"], ["A.R. Rahman", "Laufey"], "long", False, "#3B1E2B", "#FB7185", "#D19370", "#F43F5E"),
    ("aditya.aero", "Aditya Deshmukh", "he/him", "man", ["woman"], "Aerospace Engineering", "B.Tech", 2027, date(2005, 5, 29), "dating", "Stargazing from terrace, building RC planes, and chasing coastal sunsets.", ["Stargazing", "Aviation", "Photography", "Cycling"], ["Hans Zimmer", "The Local Train"], "short", False, "#1B2340", "#818CF8", "#C48462", "#6366F1"),
    ("naina.biotech", "Naina Pillai", "she/her", "woman", ["man"], "Biotechnology", "B.Tech", 2028, date(2006, 1, 25), "friends", "New to KTR, looking for library buddies and weekend Besant Nagar beach trips.", ["Beach Walks", "Sketching", "Biology", "Indie Music"], ["Prateek Kuhad", "Taylor Swift"], "curly", True, "#2E1C3D", "#C084FC", "#BA7C5C", "#A855F7"),
    ("dev.ece", "Devansh Joshi", "he/him", "man", ["woman"], "Electronics & Communication", "B.Tech", 2026, date(2004, 12, 8), "activity_partner", "Embedded systems + football every evening at 5:30 PM.", ["Football", "Robotics", "Gaming", "Chai"], ["Linkin Park", "Ritviz"], "short", False, "#17332A", "#2DD4BF", "#DF9F7D", "#14B8A6"),
    ("kavya.mba", "Kavya Sundaram", "she/her", "woman", ["man"], "School of Management", "MBA", 2026, date(2002, 10, 14), "dating", "Marketing nerd, classical dancer, and unapologetic filter coffee snob.", ["Dance", "Filter Coffee", "Startups", "Travel"], ["Ilaiyaraaja", "A.R. Rahman"], "long", False, "#3A1F2D", "#F472B6", "#B07253", "#EC4899"),
    ("arjun.cs", "Arjun Reddy", "he/him", "man", ["woman"], "Computer Science & Engineering", "B.Tech", 2027, date(2005, 6, 3), "dating", "Competitive programmer by evening, guitar strummer by midnight.", ["Guitar", "Chess", "Hackathons", "Cinema"], ["Anuv Jain", "John Mayer"], "curly", False, "#2A1F3D", "#A78BFA", "#C98B6B", "#8B5CF6"),
    ("zoya.viscom", "Zoya Merchant", "they/them", "non_binary", ["all"], "Visual Communication", "B.Sc", 2027, date(2005, 3, 21), "open_to_anything", "Zines, analog cameras, and late-night art critiques at Java.", ["Photography", "Design", "Indie Music", "Cinema"], ["Mitski", "Cigarettes After Sex"], "short", True, "#2B193D", "#F45B87", "#D89A78", "#F45B87"),
    ("pranav.mech", "Pranav Nambiar", "he/him", "man", ["woman"], "Mechanical Engineering", "B.Tech", 2027, date(2005, 11, 19), "friends", "Gym partner + weekend trekking around Yelagiri or Tada.", ["Fitness", "Trekking", "Foodie", "Motorsports"], ["The Weeknd", "A.R. Rahman"], "short", False, "#19303B", "#38BDF8", "#B97D5E", "#0EA5E9"),
    ("shruti.ai", "Shruti Bansal", "she/her", "woman", ["man"], "Artificial Intelligence", "B.Tech", 2027, date(2005, 4, 27), "dating", "Building voice agents, baking brownies in hostel, and loving indie concerts.", ["AI/ML", "Baking", "Indie Music", "Reading"], ["Prateek Kuhad", "Dua Lipa"], "wavy", True, "#381B32", "#FB7185", "#E4AF91", "#F43F5E"),
    ("nikhil.it", "Nikhil Subramanian", "he/him", "man", ["woman"], "Information Technology", "B.Tech", 2026, date(2004, 8, 5), "dating", "Full-stack dev, filter coffee enthusiast, and bad at saying no to biryani.", ["Hackathons", "Filter Coffee", "Foodie", "Badminton"], ["Anirudh", "Coldplay"], "short", False, "#1E293B", "#60A5FA", "#C78764", "#3B82F6"),
    ("aanya.arch", "Aanya Sen", "she/her", "woman", ["man", "non_binary"], "Architecture", "B.Arch", 2029, date(2005, 9, 11), "dating", "Urban sketching, thrift finds, and long conversations over cold brew.", ["Sketching", "Design", "Photography", "Travel"], ["Laufey", "Tame Impala"], "long", False, "#18332E", "#34D399", "#DF9F7D", "#10B981"),
    ("siddharth.pharma", "Siddharth Nair", "he/him", "man", ["woman"], "Pharmacy", "B.Pharm", 2027, date(2005, 12, 1), "activity_partner", "Looking for badminton and chess partners around Potheri.", ["Badminton", "Chess", "Podcasts", "Chai"], ["The Local Train", "A.R. Rahman"], "short", True, "#2C2218", "#FBBF24", "#C18361", "#D97706"),
    ("tanya.cse", "Tanya Agarwal", "she/her", "woman", ["man"], "Computer Science & Engineering", "B.Tech", 2028, date(2006, 2, 14), "dating", "UI/UX enthusiast, sunset chaser, and always down for a late-night walk.", ["Design", "Hackathons", "Indie Music", "Photography"], ["Anuv Jain", "Phoebe Bridgers"], "wavy", False, "#2F1B41", "#B5A0F5", "#E1AC8D", "#9333EA"),
    ("yash.civil", "Yashvardhan Singh", "he/him", "man", ["woman"], "Civil Engineering", "B.Tech", 2026, date(2004, 5, 16), "friends", "Photography club, cricket on Sundays, and exploring Chennai's old cafés.", ["Photography", "Cricket", "Travel", "Foodie"], ["A.R. Rahman", "Ritviz"], "short", False, "#1F2E28", "#4ADE80", "#CE906D", "#22C55E"),
    ("malavika.ece", "Malavika Menon", "she/her", "woman", ["man"], "Electronics & Communication", "B.Tech", 2027, date(2005, 10, 9), "dating", "Signal processing by day, Bharatanatyam & indie playlists by night.", ["Dance", "Indie Music", "Robotics", "Reading"], ["Prateek Kuhad", "Ilaiyaraaja"], "long", False, "#3B1B36", "#F45B87", "#B87A5B", "#E11D48"),
    ("kunal.ds", "Kunal Chatterjee", "he/him", "man", ["woman"], "Data Science", "M.Tech", 2026, date(2002, 7, 23), "dating", "Stats grad student who loves jazz, filter coffee, and quiet bookstores.", ["Reading", "Jazz", "Filter Coffee", "AI/ML"], ["Laufey", "John Mayer"], "short", True, "#1C2438", "#818CF8", "#D79A77", "#4F46E5"),
    ("ishita.biotech", "Ishita Roy", "she/her", "woman", ["man"], "Biotechnology", "B.Tech", 2027, date(2005, 3, 30), "open_to_anything", "Plant mom, open-mic poet, and fan of rainy evenings near Belmont.", ["Poetry", "Open Mic", "Chai", "Stargazing"], ["Cigarettes After Sex", "Anuv Jain"], "curly", False, "#291D3A", "#C084FC", "#C58665", "#A855F7"),
    ("farhan.cs", "Farhan Khan", "he/him", "man", ["woman"], "Computer Science & Engineering", "B.Tech", 2027, date(2005, 8, 17), "dating", "Cybersecurity club,深夜 Maggi runs, and indie cinema buff.", ["Cybersecurity", "Cinema", "Gaming", "Foodie"], ["The Weeknd", "Arctic Monkeys"], "short", False, "#1B2836", "#38BDF8", "#D49673", "#0284C7"),
    ("palak.mba", "Palak Mehta", "she/her", "woman", ["man"], "School of Management", "MBA", 2027, date(2003, 1, 11), "dating", "Finance & yoga, weekend thrift markets, and meaningful 1-on-1 conversations.", ["Yoga", "Startups", "Travel", "Reading"], ["Taylor Swift", "Prateek Kuhad"], "wavy", False, "#381B2C", "#FB7185", "#E3AE8F", "#F43F5E"),
    ("varun.aero", "Varun Krishnan", "he/him", "man", ["woman"], "Aerospace Engineering", "B.Tech", 2026, date(2004, 4, 2), "activity_partner", "Running 5Ks around campus and building flight sims.", ["Running", "Aviation", "Gaming", "Fitness"], ["Hans Zimmer", "Coldplay"], "short", True, "#162C38", "#2DD4BF", "#BA7C5C", "#0D9488"),
    ("sneha.viscom", "Sneha Paul", "she/her", "woman", ["man", "woman"], "Visual Communication", "B.Sc", 2027, date(2005, 6, 28), "friends", "Film club curator! Always looking for people to watch A24 movies with.", ["Cinema", "Photography", "Design", "Indie Music"], ["Mitski", "Tame Impala"], "long", False, "#2D193D", "#E879F9", "#CE9270", "#C026D3"),
    ("rahul.mech", "Rahul Varma", "he/him", "man", ["woman"], "Mechanical Engineering", "B.Tech", 2027, date(2005, 11, 6), "dating", "3D printing nerd, weekend surfer at Covelong, and chai loyalist.", ["Surfing", "Motorsports", "Chai", "Travel"], ["The Local Train", "Linkin Park"], "curly", False, "#18302A", "#34D399", "#C88A65", "#059669"),
    ("kriti.ai", "Kriti Sharma", "she/her", "woman", ["man"], "Artificial Intelligence", "B.Tech", 2028, date(2006, 5, 12), "dating", "Training small models and collecting cute cafe stickers around Chennai.", ["AI/ML", "Filter Coffee", "Sketching", "Music"], ["Anuv Jain", "Laufey"], "wavy", True, "#2B1A3E", "#B5A0F5", "#E5B293", "#8B5CF6"),
    ("omkar.law", "Omkar Kulkarni", "he/him", "man", ["woman"], "School of Law", "BA LLB", 2026, date(2003, 9, 20), "open_to_anything", "Constitutional law nerd, vinyl collector, and late-night debates at UB.", ["Debate", "Jazz", "Reading", "Cinema"], ["A.R. Rahman", "John Mayer"], "short", False, "#2A2018", "#FBBF24", "#D0916F", "#D97706"),
]


DEMO_PROFILE_STORIES = (
    ("Our first date should involve…", "Filter coffee and a walk long enough to find out whose campus shortcuts are better.",
     "A day worth repeating", "That afternoon after the last exam when everyone stayed on campus anyway.",
     "Pick a plan after class", ["Filter coffee at Java Green", "A slow walk around campus", "A board game at the café"]),
    ("The song that explains my personality…", "Anything with an unreasonably long intro. I take a while to warm up to crowds.",
     "My happy place", "Somewhere I can hear the playlist without shouting over it.",
     "Which playlist are we making?", ["Rainy-day indie", "Old film soundtracks", "Music for the long bus ride"]),
    ("My most controversial food opinion…", "The best campus snack is whatever your friend orders for themselves.",
     "The story behind this", "We said we would take one photo and then go find snacks.",
     "What should we order for the table?", ["Masala fries", "Something with paneer", "Everyone picks one thing"]),
    ("A goal I'm working towards…", "Finishing a tiny side project and showing it at the next club meetup.",
     "My favourite campus corner", "I come here between lectures when I need ten quiet minutes.",
     "What would you try for a weekend?", ["A pottery class", "A sunrise photo walk", "A student film screening"]),
)


def demo_identities():
    identities = {
        **{student["email"]: f'demo_{student["avatar"][0]}_v2' for student in CORE_STUDENTS},
        **{f'{row[0]}@{DEMO_EMAIL_DOMAIN}': f'demo_{row[0].replace(".", "_")}_v2' for row in EXTRA_PROFILES},
    }
    # Existing local demo databases keep their identities, interactions and media.
    identities.update({
        f"{email.split('@', 1)[0]}@{LEGACY_DEMO_EMAIL_DOMAIN}": avatar
        for email, avatar in identities.items()
    })
    return identities
def enrich_demo_profiles(db: Session) -> int:
    updated = 0
    for email, photo_id in demo_identities().items():
        profile = db.query(Profile).join(User).filter(User.email == email).first()
        if not profile or not any(photo["id"] == photo_id for photo in profile.photos_json or []):
            continue
        metadata = profile.personality_json or {}
        if metadata.get("_rich_demo_seeded"):
            continue
        question, answer, photo_prompt, caption, poll_question, choices = DEMO_PROFILE_STORIES[updated % len(DEMO_PROFILE_STORIES)]
        prompts = profile.prompts_json or []
        if len(prompts) < 4:
            profile.prompts_json = [*prompts, {"question": question, "answer": answer}]
        profile.photos_json = [
            {**photo, "prompt": photo_prompt, "caption": caption}
            if photo["id"] == photo_id and not (photo.get("prompt") or photo.get("caption")) else photo
            for photo in profile.photos_json
        ]
        if not profile.poll_json:
            profile.poll_json = {"id": uuid4().hex, "question": poll_question, "answers": choices}
        profile.personality_json = {**metadata, "_rich_demo_seeded": 1}
        updated += 1
    return updated


def enrich_demo_discovery(db: Session) -> int:
    now = datetime.now(timezone.utc)
    updated = 0
    for index, (email, photo_id) in enumerate(demo_identities().items()):
        profile = db.query(Profile).join(User).filter(User.email == email).first()
        if not profile or not any(photo["id"] == photo_id for photo in profile.photos_json or []):
            continue
        metadata = profile.personality_json or {}
        if metadata.get("_discovery_demo_seeded"):
            continue
        if profile.discovery_json is None and index % 7:
            def attribute(value, visible=True):
                return {"values": [value], "visible": visible}

            attributes = {
                "communication": attribute(("Texting", "In person", "A mix")[index % 3]),
                "languages": {"values": ["English", ("Tamil", "Hindi", "Malayalam", "Telugu")[index % 4]], "visible": True},
                "region": attribute(("Chennai", "Kerala", "Bengaluru", "Mumbai")[index % 4], index % 3 != 0),
                "food": attribute(("Vegetarian", "Open to most food", "Vegan", "Street food")[index % 4]),
                "social_energy": {"values": [], "visible": index % 3 != 0},
                "first_date": attribute(("Filter coffee", "A campus walk", "Live music", "A board game")[index % 4]),
            }
            if index % 3:
                attributes["ambitions"] = attribute(("Research", "Build a startup", "Creative work")[index % 3])
            if index % 2:
                attributes["smoking"] = attribute("Never")
                attributes["drinking"] = attribute(("Never", "Occasionally")[(index // 2) % 2], index % 3 != 0)
            matching = {}
            if profile.handle in {"kriti.ai", "omkar.law"}:
                matching["languages"] = {"mode": "dealbreaker", "values": ["English"]}
            elif index % 3 == 1:
                matching["first_date"] = {"mode": "preferred", "values": attributes["first_date"]["values"]}
            profile.discovery_json = {"attributes": attributes, "matching": matching}
        if profile.completed_at is None:
            profile.completed_at = now - timedelta(days=3 + index % 12 if index % 3 == 0 else 40 + index)
        profile.personality_json = {**metadata, "_discovery_demo_seeded": 1}
        updated += 1
    return updated


def seed_database(db: Session, *, include_demo: bool = True, include_game_examples: bool = False) -> None:
    """Idempotently seed SRM KTR, secondary campuses, 34 fictional students, hangouts, and sample data."""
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

    if not include_demo:
        db.commit()
        return

    pw_hash = hash_password(DEMO_PASSWORD)
    users_by_handle: dict[str, User] = {}

    # Seed core students
    for s in CORE_STUDENTS:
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
            pronouns=s["pronouns"],
            gender=s["gender"],
            interested_in_json=s["interested_in"],
            department=s["department"],
            degree_level=s["degree_level"],
            graduation_year=s["graduation_year"],
            bio=s["bio"],
            intent=s["intent"],
            prompts_json=s["prompts"],
            interests_json=s["interests"],
            music_taste_json=s["music"],
            personality_json=s["personality"],
            photos_json=[photo],
            is_incognito=s["is_incognito"],
            show_department=True,
            onboarding_completed=True,
            photo_verified=s["photo_verified"],
        )
        db.add(profile)
        users_by_handle[s["handle"]] = user

    # Seed 26 additional diverse fictional profiles
    for idx, row in enumerate(EXTRA_PROFILES):
        (
            handle, name, pronouns, gender, interested_in, dept, degree, grad_year,
            bdate, intent, bio, interests, artists, hair_style, glasses,
            bg_hex, ac_hex, skin_hex, shirt_hex,
        ) = row
        user = User(
            email=f"{handle}@{DEMO_EMAIL_DOMAIN}",
            password_hash=pw_hash,
            campus_id=srm_ktr.id,
            is_verified=True,
            is_admin=False,
            is_active=True,
            birth_date=bdate,
            age_verified_18_plus=True,
        )
        db.add(user)
        db.flush()

        initials = "".join(part[0] for part in name.split()[:2]).upper()
        photo = media_service.generate_demo_avatar(
            handle.replace(".", "_"),
            initials,
            bg_hex,
            ac_hex,
            skin_hex=skin_hex,
            hair_hex="#1D1526",
            shirt_hex=shirt_hex,
            hair_style=hair_style,
            glasses=glasses,
        )
        profile = Profile(
            user_id=user.id,
            handle=handle,
            display_name=name,
            pronouns=pronouns,
            gender=gender,
            interested_in_json=interested_in,
            department=dept,
            degree_level=degree,
            graduation_year=grad_year,
            bio=bio,
            intent=intent,
            prompts_json=[
                {"question": "AfterClass ritual", "answer": f"Unwinding after {dept.split()[0]} lectures with good music."},
            ],
            interests_json=interests,
            music_taste_json={"artists": artists, "genres": ["Indie"], "anthem": ""},
            personality_json={
                "social_energy": 2 + (idx % 4),
                "spontaneity": 2 + ((idx + 1) % 4),
                "night_owl": 2 + ((idx + 2) % 4),
                "deep_talk": 3 + (idx % 3),
                "adventure": 2 + ((idx + 1) % 4),
            },
            photos_json=[photo],
            is_incognito=False,
            show_department=True,
            onboarding_completed=True,
            photo_verified=(idx % 3 == 0),
        )
        db.add(profile)
        users_by_handle[handle] = user

    db.flush()

    aarav = users_by_handle["aarav.cse"]
    ananya = users_by_handle["ananya.ece"]
    meera = users_by_handle["meera.arch"]
    tara = users_by_handle["tara.design"]
    rohan = users_by_handle["rohan.ai"]
    kabir = users_by_handle["kabir.biotech"]

    # Ananya & Tara already liked Aarav (Tara is incognito, so she's visible to Aarav!)
    db.add(
        Swipe(
            from_user_id=ananya.id,
            to_user_id=aarav.id,
            action="super_note",
            note="Saw your Java Green prompt — iced filter coffee sometime?",
            liked_item_type="prompt",
            liked_item_ref="My ideal AfterClass evening on campus",
        )
    )
    db.add(Swipe(from_user_id=tara.id, to_user_id=aarav.id, action="like", liked_item_type="photo", liked_item_ref="demo_aarav_v2"))

    # Ananya also added Aarav as a Secret Crush -> adding @ananya.ece triggers instant Mutual Reveal!
    db.add(SecretCrush(user_id=ananya.id, target_handle="aarav.cse"))

    # Pre-existing match & conversation between Aarav and Meera
    db.add(Swipe(from_user_id=aarav.id, to_user_id=meera.id, action="like"))
    db.add(Swipe(from_user_id=meera.id, to_user_id=aarav.id, action="like"))
    u1, u2 = sorted([aarav.id, meera.id])
    match = Match(user1_id=u1, user2_id=u2, origin="swipe", compatibility_score=91, is_active=True)
    db.add(match)
    db.flush()

    opening = {"id": str(uuid4()), "category": "college", "question": "What is your most relatable campus hot take?"}
    db.add(ChatPreferences(user_id=aarav.id, opening_moves=[opening], match_note="I like swapping playlists and finding new coffee spots."))
    db.add(ChatPreferences(user_id=meera.id, opening_moves=[{
        "id": str(uuid4()), "category": "music", "question": "What's a song you never skip?",
    }], match_note="I may reply after studio, but I always make time for a good story."))
    first = Message(match_id=match.id, sender_id=meera.id,
                    content="Hey Aarav! Loved your 8 AM lab hot take haha.", opening_question=opening["question"], is_read=True)
    db.add(first)
    db.flush()
    db.add_all([
        Message(match_id=match.id, sender_id=aarav.id, content="Haha it's pure survival at this point. How's studio going?",
                reply_to_id=first.id, edited_at=datetime.now(timezone.utc), is_read=True),
        Message(match_id=match.id, sender_id=meera.id, content="Surviving on cold coffee! Are you heading to Java Green after 4?", is_read=False),
        MessageReaction(message_id=first.id, user_id=aarav.id, emoji="laugh"),
    ])
    archived_pair = sorted([kabir.id, users_by_handle["vikram.mech"].id])
    archived_demo = Match(user1_id=archived_pair[0], user2_id=archived_pair[1], origin="swipe", is_active=True)
    db.add(archived_demo)
    db.flush()
    db.add(ConversationSettings(match_id=archived_demo.id, user_id=kabir.id, archived=True))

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

    db.add(
        Notification(
            user_id=aarav.id,
            type="message",
            title="New AfterClass message",
            body="Open Chats to read it.",
            link=f"/chat/{match.id}",
            is_read=False,
        )
    )

    db.add(
        Report(
            reporter_id=rohan.id,
            reported_user_id=users_by_handle["vikram.mech"].id,
            category="spam",
            severity="low",
            details="Test moderation queue entry: promotional club link posted in bio.",
            status="pending",
        )
    )

    db.flush()
    enrich_demo_profiles(db)
    enrich_demo_discovery(db)
    seed_campus_hub(db, demo_identities())
    if include_game_examples:
        from app.scripts.seed_games import seed_game_examples
        from app.scripts.seed_double_dates import seed_double_date_examples
        from app.scripts.seed_experiences import seed_experiences
        from app.scripts.seed_moments import seed_moment_examples

        seed_game_examples(db, archived_demo, now)
        seed_double_date_examples(db, users_by_handle, now)
        seed_moment_examples(db, meera, aarav, match, now)
        seed_experiences(db, match, archived_demo, aarav, meera, now)
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--enrich-rich-demo", action="store_true", help="Add rich content to existing local demo profiles.")
    parser.add_argument("--enrich-discovery-demo", action="store_true", help="Add Discovery preferences to local fictional profiles.")
    parser.add_argument('--enrich-campus-demo', action='store_true', help='Add Campus Hub demo content locally.')
    args = parser.parse_args()
    if (args.enrich_rich_demo or args.enrich_discovery_demo or args.enrich_campus_demo) and not settings.is_development:
        parser.error("Demo enrichment is available only in development.")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, include_demo=settings.is_development, include_game_examples=settings.is_development)
        if args.enrich_rich_demo:
            print(f"Enriched {enrich_demo_profiles(db)} existing fictional profiles.")
            db.commit()
        if args.enrich_discovery_demo:
            print(f"Enriched Discovery for {enrich_demo_discovery(db)} fictional profiles.")
            db.commit()
        if args.enrich_campus_demo:
            print(f'Enriched Campus Hub for {seed_campus_hub(db, demo_identities())} fictional profiles.')
            db.commit()
        print('AfterClass database seed completed.')
    finally:
        db.close()


if __name__ == "__main__":
    main()
