"""Original prompts and generic planning options for four-person AfterClass groups."""

STARTERS = (
    "What would each person pick for a shared karaoke queue?",
    "Which two subjects would you put on a team trivia quiz?",
    "What snack should we bring for a game night?",
    "What tiny adventure would fit into a free afternoon?",
    "What would everyone bring to a picnic?",
    "Which board game deserves a campus tournament?",
    "What song makes your commute feel like a film?",
    "What would you put on a menu for a one-night café?",
    "Which club workshop would you try as beginners?",
    "What could each of us teach the group in ten minutes?",
    "Which favourite food is best shared?",
    "What place on campus changed how you spend breaks?",
    "What good thing happened on a day you expected to be boring?",
    "What fictional place would make a good group outing?",
    "What music genre should we each pick one song from?",
    "What everyday skill would make a funny four-person contest?",
    "What indoor plan would rescue a rainy afternoon?",
    "What easy activity could get all four of us outside?",
    "What movie would make good conversation afterwards?",
    "What book would you choose for a one-meeting book club?",
    "Which kitchen mistake has a story behind it?",
    "What would you draw on a postcard from campus?",
    "What campus tradition would you invent?",
    "What game could we play with a deck of cards?",
    "What would make a simple lunch feel like a small celebration?",
    "Which flavour combination should everyone try once?",
    "What shared project could we finish in one evening?",
    "What would your ideal weekend leave time for?",
    "Which sport would be most fun if everyone were a beginner?",
    "What might surprise someone about your favourite hobby?",
    "What were your favourite songs to share with friends this year?",
    "What low-cost outing would you look forward to repeating?",
)

QUESTIONS = (
    ("trivia", "What would you pick for a friendly competition?", "Team trivia", "Board games"),
    ("food", "How should we try something new to eat?", "Make a dish together", "Share a few snacks"),
    ("outdoors", "Which outdoor break sounds better?", "A campus walk", "A picnic"),
    ("music", "What would you do with the music queue?", "Each play a favourite", "Choose a new genre together"),
    ("rain", "What's a good rainy-day detour?", "A film", "A craft workshop"),
    ("pace", "What makes a good first group outing?", "One short activity", "An afternoon with a few stops"),
    ("sport", "What would you bring to a sports meetup?", "A badminton racket", "Something to share afterwards"),
    ("event", "What kind of campus event would you try together?", "A festival", "A hands-on workshop"),
    ("meal", "What should an outing make time for?", "Coffee and conversation", "Dessert and a game"),
    ("creative", "Which shared souvenir would you make?", "A tiny sketchbook", "A playlist"),
    ("books", "What would you pick for a group challenge?", "Find an unusual short story", "Solve a quick mystery"),
    ("warmup", "How would you ease into conversation?", "Pick an activity first", "Swap a few campus stories"),
    ("weekend", "Which part of the weekend sounds good for a group plan?", "A relaxed morning", "An early evening"),
    ("break", "What works for a short break together?", "Play a quick game", "Stop somewhere for a snack"),
    ("festival", "What would you do first at a festival?", "Find the live music", "See what people are making"),
)

PLAN_MENUS = {
    "activity": ("Coffee", "Campus festival", "Badminton", "Movie", "Board games", "Picnic", "Live music",
                 "Dessert", "Trivia night", "Bowling", "Campus walk", "Art workshop"),
    "food": ("Café snacks", "Vegetarian meal", "Dessert", "Bring snacks", "No food plans", "Flexible"),
    "budget": ("Free", "Under ₹200", "₹200–500", "₹500–1,000", "Flexible"),
    "window": ("After classes", "Evenings", "Weekends", "Flexible"),
    "setting": ("Indoor", "Outdoor", "Flexible"),
    "duration": ("About 30 minutes", "About an hour", "A couple of hours", "Flexible"),
}


def date_options(responses: list[dict]) -> dict:
    categories = {}
    for name, options in PLAN_MENUS.items():
        votes = [response[name]["option"] for response in responses]
        strict = {response[name]["option"] for response in responses if response[name]["strict"]}
        valid = sorted((option for option in options if not strict or strict == {option}),
                       key=lambda option: (-votes.count(option), options.index(option)))
        categories[name] = {"suggestion": valid[0] if valid else None, "alternatives": valid,
                            "firm_conflict": len(strict) > 1}
    return categories
