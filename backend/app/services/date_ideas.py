"""Versioned, original ideas for two people. Budget and duration are indicative."""
LIBRARY_VERSION = 1
BUDGETS = ("Free", "Under ₹200", "₹200–500", "₹500–1,000")
SETTINGS = ("Indoor", "Outdoor", "Either setting")
WINDOWS = ("After class", "Evening", "Weekend")
# Each entry includes a stable slug, suggested budget band, duration, setting and energy.
_LIBRARY = {
    "Free": [
        ("photo-walk", "Campus photography walk", 0, 45, "Outdoor", "Balanced", "Photography", "Pick a colour and each photograph three public things that match it."),
        ("sunset-questions", "Sunset conversation", 0, 45, "Outdoor", "Relaxed", "Conversation", "Find a public place to watch the sky and trade questions about your week."),
        ("borrow-a-book", "Library book exchange", 0, 30, "Indoor", "Relaxed", "Reading", "Each pick a book you would lend the other person and read the first paragraph together."),
        ("campus-colours", "A walk by colour", 0, 40, "Outdoor", "Balanced", "Walking", "Choose a colour at each turn and look for it as you walk through public campus paths."),
        ("sky-sketch", "Cloud sketching", 0, 30, "Outdoor", "Relaxed", "Sketching", "Bring paper you already have and draw what you see in the clouds."),
    ],
    "Budget-friendly": [
        ("dessert-duo", "One dessert each", 1, 45, "Indoor", "Relaxed", "Dessert", "Agree on a small budget and each choose a dessert you are curious about."),
        ("chopstick-challenge", "Budget snack challenge", 1, 45, "Either setting", "Balanced", "Food", "Set a small spending limit and explain why you picked your own snack."),
        ("paper-shop", "Stationery treasure hunt", 1, 60, "Indoor", "Balanced", "Stationery", "Browse for the smallest thing that would make a friend's desk feel more cheerful."),
        ("shelf-search", "Bookstore browsing", 1, 60, "Indoor", "Relaxed", "Reading", "Find a title that would make a good name for the story of your semester."),
        ("chai-and-cards", "Chai and a card game", 1, 55, "Either setting", "Relaxed", "Card games", "Bring a deck and take turns choosing a game with short rules."),
    ],
    "Food": [
        ("breakfast-stories", "Breakfast stories", 2, 60, "Indoor", "Relaxed", "Breakfast", "Choose a breakfast you both feel comfortable with and share the story of a favourite family meal."),
        ("dosa-discussion", "Dosa tasting", 2, 60, "Indoor", "Balanced", "South Indian food", "Pick different fillings and compare what you like about each one."),
        ("biscuit-pairing", "Tea and biscuit pairing", 1, 45, "Either setting", "Relaxed", "Tea", "Bring or choose biscuits you enjoy and discuss which tastes best with your tea."),
        ("juice-duo", "A juice flavour swap", 1, 35, "Either setting", "Relaxed", "Fruit", "Compare the flavours you would put together in a drink."),
        ("favourite-meal", "Share a favourite dish idea", 3, 90, "Indoor", "Relaxed", "Cooking", "Pick a meal you can both eat and explain what makes it a personal favourite."),
    ],
    "Outdoors": [
        ("picnic-packing", "Pack a picnic", 1, 70, "Outdoor", "Relaxed", "Picnics", "Bring snacks you both enjoy and find a suitable public place to sit."),
        ("tree-mapping", "Look for five different trees", 0, 45, "Outdoor", "Balanced", "Nature", "Walk a familiar route and compare leaves or colours along the way."),
        ("morning-walk", "A slow morning walk", 0, 40, "Outdoor", "Relaxed", "Walking", "Meet somewhere public and choose a route that feels comfortable to both of you."),
        ("kite-spot", "Take a kite out", 1, 60, "Outdoor", "Active", "Kites", "Bring a simple kite and look for a public open space where flying is allowed."),
        ("chalk-doodles", "Outdoor chalk drawings", 1, 40, "Outdoor", "Balanced", "Drawing", "On a surface that allows chalk, try illustrating one ordinary campus object together."),
    ],
    "Indoors": [
        ("three-moves", "Quick board games", 0, 60, "Indoor", "Balanced", "Board games", "Bring games you already have and teach each other one short round."),
        ("rainy-puzzle", "The rainy-day puzzle", 1, 65, "Indoor", "Relaxed", "Puzzles", "Bring a puzzle to a shared public seating area and see how much you can finish before a break."),
        ("film-scene", "Discuss a favourite film scene", 0, 45, "Indoor", "Relaxed", "Movies", "Each describe a memorable scene and what made it stick with you."),
        ("trivia-evening", "A two-person trivia night", 0, 55, "Indoor", "Balanced", "Trivia", "Write five questions for each other on topics you enjoy."),
        ("museum-notes", "Look at a public exhibition", 2, 80, "Indoor", "Balanced", "Exhibitions", "Choose one piece you would both like to know more about and compare first impressions."),
    ],
    "Creative": [
        ("coffee-sketch", "Coffee and sketching", 1, 60, "Indoor", "Relaxed", "Sketching", "Bring a pencil and sketch each other's drink, then add one imaginary detail."),
        ("folding-paper", "Try paper folding", 0, 45, "Indoor", "Balanced", "Crafts", "Bring scrap paper and try folding two simple shapes from memory."),
        ("mini-comic", "Draw a three-panel comic", 0, 50, "Either setting", "Relaxed", "Comics", "Each draw a panel from a fictional campus day and invent the ending together."),
        ("collage-day", "Make a paper collage", 1, 55, "Indoor", "Relaxed", "Art", "Use leftover paper to assemble a little map of an imaginary afternoon."),
        ("arts-class", "Try a beginner art workshop", 3, 120, "Indoor", "Balanced", "Crafts", "Choose a technique neither of you has tried and check the materials needed before agreeing."),
    ],
    "Music": [
        ("first-three-songs", "Three tracks each", 0, 45, "Either setting", "Relaxed", "Playlists", "Make a short shared list for a theme you both like and explain one pick each."),
        ("karaoke-crowd", "Karaoke at your own pace", 2, 75, "Indoor", "Active", "Karaoke", "Pick familiar songs and agree together on how much you feel like singing."),
        ("live-free", "Catch a public music performance", 0, 60, "Either setting", "Balanced", "Live music", "Look for an openly advertised free performance and agree on a comfortable place to watch."),
        ("liner-notes", "Talk through a favourite album", 0, 55, "Indoor", "Relaxed", "Albums", "Choose an album one of you likes and trade thoughts on its mood and sequencing."),
        ("campus-rhythm", "Find a rhythm together", 0, 35, "Outdoor", "Balanced", "Music", "In an appropriate public space, try tapping a rhythm for the other person to continue."),
    ],
    "Sports": [
        ("badminton-practice", "Badminton rally", 0, 50, "Either setting", "Active", "Badminton", "Bring equipment you already have and try for a longer rally together."),
        ("table-trade", "Table tennis practice", 1, 50, "Indoor", "Active", "Table tennis", "Swap a serving tip each if a public table is available."),
        ("basket-practice", "Shoot some hoops", 0, 50, "Outdoor", "Active", "Basketball", "Pick a public court that is free to use and take turns choosing a spot to shoot from."),
        ("gentle-jog", "A gentle walk-and-jog", 0, 35, "Outdoor", "Active", "Running", "Agree on an easy pace and take walking breaks whenever either person wants one."),
        ("soft-throws", "A casual frisbee session", 0, 45, "Outdoor", "Active", "Frisbee", "Bring a disc and choose an open public area away from busy paths."),
    ],
    "Campus-friendly": [
        ("campus-festival", "Explore a campus festival", 2, 90, "Either setting", "Active", "Campus events", "Look at the official programme together and pick a couple of activities you both want to explore."),
        ("club-display", "Browse campus club displays", 0, 55, "Either setting", "Balanced", "Student clubs", "When public displays are available, take turns picking one that interests you."),
        ("campus-corners", "Compare favourite public campus corners", 0, 45, "Outdoor", "Relaxed", "Campus life", "Each choose one public spot you like and explain what you notice there."),
        ("campus-postcard", "Write a campus postcard", 0, 40, "Either setting", "Relaxed", "Writing", "Describe a small detail from campus as if you were writing to someone seeing it for the first time."),
        ("open-lecture", "Attend an open campus talk", 0, 75, "Indoor", "Balanced", "Learning", "Check the public event listing and choose one question on the topic to discuss afterward."),
    ],
    "Relaxed": [
        ("one-good-thing", "Trade one good thing from the week", 0, 30, "Either setting", "Relaxed", "Conversation", "Find public seating and each tell the story behind one small good thing."),
        ("reading-half-hour", "A quiet reading break", 0, 40, "Indoor", "Relaxed", "Reading", "Bring your own books and share one thing you noticed after reading for a while."),
        ("window-tea", "A window-seat tea break", 1, 45, "Indoor", "Relaxed", "Tea", "Choose a quiet public spot and put your phones away for part of the break if you both want to."),
        ("postcard-cards", "Make postcards for friends", 1, 55, "Either setting", "Relaxed", "Crafts", "Draw a small card for someone who has made your semester easier."),
        ("shared-crossword", "A short crossword together", 0, 35, "Either setting", "Relaxed", "Puzzles", "Bring a puzzle you already have and explain a clue you found funny."),
    ],
    "Adventurous": [
        ("new-route", "Find a different campus route", 0, 55, "Outdoor", "Active", "Exploring", "Choose a destination you both know and take a public route neither of you usually uses."),
        ("outdoor-challenge", "Public photo scavenger hunt", 0, 60, "Outdoor", "Active", "Photography", "Make a list of objects to spot and keep the photos focused on public details."),
        ("first-bowling", "Try a bowling round", 3, 90, "Indoor", "Active", "Bowling", "Check the venue's public information and agree on a budget before you go."),
        ("dance-steps", "Learn two dance steps", 0, 45, "Outdoor", "Active", "Dancing", "Choose a simple move each and try it in a suitable public space."),
        ("choose-a-skill", "Try a new public workshop", 3, 120, "Either setting", "Balanced", "Learning", "Look for a beginner session that fits your shared time and budget."),
    ],
    "Study and coffee": [
        ("quiet-sprint", "A study sprint and coffee", 1, 70, "Indoor", "Relaxed", "Studying", "Pick one task each, work quietly for 25 minutes and then decide when to take a break."),
        ("flashcard-exchange", "Swap a few flashcards", 0, 45, "Indoor", "Balanced", "Studying", "Each bring a handful of cards and try explaining a topic in plain language."),
        ("subject-tour", "A tour of each other's subjects", 0, 45, "Either setting", "Relaxed", "Learning", "Each bring one diagram or idea that someone outside your course could enjoy."),
        ("brainstorm-two", "Brainstorm a small project", 1, 55, "Indoor", "Balanced", "Projects", "List things you would be interested in making for campus and sketch an idea each."),
        ("campus-reading-notes", "Coffee and reading notes", 1, 55, "Indoor", "Relaxed", "Reading", "Share a short article you can both access and discuss one idea from it."),
    ],
}

_ACTIVITY = {
    "Free": "Walks and conversation", "Budget-friendly": "Food and cafés", "Food": "Food and cafés",
    "Outdoors": "Outdoors", "Indoors": "Games and culture", "Creative": "Creative",
    "Music": "Music", "Sports": "Sports", "Campus-friendly": "Campus events", "Relaxed": "Walks and conversation",
    "Adventurous": "Outdoors", "Study and coffee": "Study and coffee",
}
_FOOD = {"Budget-friendly", "Food", "Study and coffee"}
IDEAS = {
    slug: {
        "id": slug, "version": LIBRARY_VERSION, "title": title, "category": category, "activity": _ACTIVITY[category],
        "budget": BUDGETS[budget], "minutes": minutes, "setting": setting, "energy": energy, "interests": [interest],
        "description": description, "food": (
            ["Choose together", "Vegetarian friendly"] if category in _FOOD
            else ["No food needed"] if slug != "picnic-packing" else ["Choose together", "Bring your own", "Vegetarian friendly"]
        ),
        "consideration": "Check public access and any equipment needs together." if setting != "Indoor"
        else "Check public access, any fees and whether you need to bring supplies.",
    }
    for category, rows in _LIBRARY.items()
    for slug, title, budget, minutes, setting, energy, interest, description in rows
}
ACTIVITIES = tuple(dict.fromkeys(_ACTIVITY.values()))
ROULETTE_MENUS = [
    {"id": "activity", "label": "Activities", "options": list(ACTIVITIES), "multiple": True},
    {"id": "budget", "label": "Budget per person", "options": list(BUDGETS)},
    {"id": "window", "label": "General availability", "options": list(WINDOWS)},
    {"id": "duration", "label": "Duration", "options": ["Up to 45 minutes", "Up to 75 minutes", "Up to two hours"]},
    {"id": "food", "label": "Food", "options": ["No food needed", "Choose together", "Vegetarian friendly", "Bring your own"]},
    {"id": "setting", "label": "Setting", "options": ["Indoor", "Outdoor"]},
    {"id": "energy", "label": "Energy", "options": ["Relaxed", "Balanced", "Active"]},
]
