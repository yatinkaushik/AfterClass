from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

CAMPUS_TIME = timezone(timedelta(hours=5, minutes=30))

def campus_timezone(name: str) -> tzinfo:
    # The supported Indian campuses work on Windows installations without an IANA database.
    return CAMPUS_TIME if name == 'Asia/Kolkata' else ZoneInfo(name)


QUESTIONS = (
    "What is one tiny campus moment that always improves your day?",
    "What is a hobby you would love to learn from someone?",
    "What song are you currently replaying after class?",
    "What is a green flag you notice when meeting someone?",
    "What are you working toward this semester?",
    "What small thing makes you feel at home on campus?",
    "What is an interest you could talk about for hours?",
    "What quality do you value most in a friend or partner?",
    "How do you like to spend an evening with no deadlines?",
    "What album would you recommend for a long study break?",
    "Which campus tradition would you start?",
    "What is something you are proud of learning recently?",
)


def daily_window(now: datetime | None = None, *, zone: tzinfo = CAMPUS_TIME) -> tuple[str, str, datetime]:
    local = (now or datetime.now(timezone.utc)).astimezone(zone)
    day = local.date()
    refresh = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=zone)
    return day.isoformat(), QUESTIONS[day.toordinal() % len(QUESTIONS)], refresh


def shared_answer(profile, day: str | None = None):
    answer = profile.daily_answer_json
    if answer and answer.get("shared") is True and answer.get("date") == (day or daily_window()[0]):
        return {key: answer[key] for key in ("date", "question", "answer")}
    return None


# Stable slugs support bookmarks. Each campus can supply its own public meeting spots.
IDEAS_BY_CAMPUS = {
    "srm-ktr": (
        ("filter-coffee", "Coffee and a campus catch-up", "coffee", "Small café budget", "Java Green",
         "Meet by Java Green for coffee or bring a drink and catch up in a public seating area."),
        ("study-sprint", "A study sprint for two", "study", "Free", "University Building (UB)",
         "Pick one task each, work for 25 minutes, then take a short break together in a public study space."),
        ("playlist-swap", "An after-class playlist swap", "music", "Free", "Tech Park",
         "Trade three song recommendations in a public seating area and tell each other why you chose them."),
        ("campus-walk", "A walk past the University Building", "explore", "Free", "University Building (UB)",
         "Take a short walk together along the public campus paths and trade stories about your favourite spots."),
        ("friendly-rally", "A friendly campus rally", "sports", "Bring your own equipment", "Tech Park",
         "Meet at Tech Park and pick an open area where casual sport is permitted. Take turns choosing a game."),
        ("drawing-break", "Sketchbook break", "creative", "Free with supplies you have", "Java Green",
         "Bring a pencil and paper, sit somewhere public, and sketch the same scene from two viewpoints."),
        ("campus-conversation", "A conversation between lectures", "casual", "Free", "TP Ganesan Auditorium",
         "Meet outside in a public area and take turns asking a question you would actually like to answer."),
    ),
}


def campus_ideas(slug: str) -> list[dict]:
    return [
        dict(zip(("id", "title", "category", "budget", "spot", "description"), item))
        for item in IDEAS_BY_CAMPUS.get(slug, ())
    ]
