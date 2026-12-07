"""Original AfterClass questions. Keep identifiers stable when revising wording."""
from random import SystemRandom
from app.services.date_ideas import LIBRARY_VERSION, ROULETTE_MENUS
from app.services.music_themes import AUX_THEMES

CONTENT_VERSION = 1

CATALOGUE = {
    "vibe": {"title": "Vibe Check", "description": "Find the little things you have in common.",
             "minutes": "3–7 min", "depth": "Get to know each other", "rounds": [5, 10]},
    "truths": {"title": "Two Truths and a Lie", "description": "Trade real stories and one convincing invention.",
               "minutes": "3–8 min", "depth": "Storytelling", "rounds": [2, 4]},
    "date": {"title": "Build a Date", "description": "Compare preferences and build a plan together.",
             "minutes": "4–8 min", "depth": "Plan together", "rounds": [1]},
    "aux": {"title": "Pass the Aux", "description": "Pick tracks independently and reveal your choices after each theme.",
            "minutes": "3–7 min", "depth": "Music exchange", "rounds": [3, 5]},
    "roulette": {"title": "Date Roulette", "description": "Find a date idea that fits both sets of preferences.",
                 "minutes": "4–8 min", "depth": "Plan together", "rounds": [1]},
    "rapid": {"title": "Rapid Fire", "description": "Answer quick questions at your own pace, then compare.",
              "minutes": "2–5 min", "depth": "Light conversation", "rounds": [5, 10], "campus": True},
    "rather": {"title": "Would You Rather", "description": "Pick between two possibilities and compare your choices.",
               "minutes": "2–5 min", "depth": "Light conversation", "rounds": [5, 10], "campus": True},
    "favourite": {"title": "Guess My Favourite", "description": "Pick a favourite, then see if your match can guess it.",
                  "minutes": "3–8 min", "depth": "Playful guessing", "rounds": [2, 4]},
}

VIBE = {
    "Personality": [
        ("reset", "How do you reset after a busy week?", "A change of scenery", "A familiar comfort"),
        ("photo", "How do you remember a good day?", "Take a few photos", "Write down a detail"),
        ("new-skill", "How do you pick up a new skill?", "Watch someone do it", "Try it hands-on"),
        ("quiet", "What's your preferred kind of quiet?", "A library corner", "An early morning outdoors"),
        ("souvenir", "What are you more likely to keep as a souvenir?", "A ticket stub", "A postcard"),
        ("story", "What keeps you interested in a story?", "The characters", "The setting"),
    ],
    "Communication": [
        ("catch-up", "When would you rather catch up?", "Little messages throughout the day", "One unhurried chat at night"),
        ("good-news", "How do you like to share good news?", "A text right away", "The next time we talk"),
        ("conversation", "What kind of conversation comes naturally to you?", "Deep conversation", "Playful banter"),
        ("space", "What helps after a small misunderstanding?", "Talking it through soon", "A little time to think"),
        ("reaction", "What's your go-to reply to something funny?", "An inconveniently long laugh", "A perfectly timed emoji"),
        ("plans", "How do you prefer to make plans together?", "A quick call", "A few clear texts"),
    ],
    "Relationships": [
        ("thoughtful", "What feels more thoughtful to you?", "Remembering a small detail", "Making time for a long conversation"),
        ("tradition", "What would you rather make a tradition together?", "A favourite monthly meal", "A different outing each month"),
        ("together", "What's a good way to spend time together?", "Learn a skill together", "Show each other our own hobbies"),
        ("encouragement", "What kind of encouragement stays with you?", "A thoughtful note", "Someone showing up"),
        ("surprise", "What kind of surprise would you enjoy?", "A tiny picked-out gift", "An unexpected invitation"),
        ("milestone", "How would you celebrate a small milestone together?", "A quiet toast", "A little adventure"),
    ],
    "Lifestyle": [
        ("morning", "Which part of the day feels more like yours?", "Early morning", "Late evening"),
        ("weekend", "What would improve a free Saturday?", "A loose plan", "No plans at all"),
        ("outing", "Which outing would you pick?", "Explore somewhere new", "Revisit a favourite"),
        ("cook", "What kind of meal sounds more satisfying?", "Cooking something new", "Making a tried-and-tested favourite"),
        ("unplug", "What helps you put your phone down?", "A physical book", "A walk outside"),
        ("rain", "What's a good rainy-day ritual?", "Watch a familiar film", "Make something warm to drink"),
    ],
    "Music": [
        ("night", "Which evening would you pick?", "A live concert", "A quiet listening night"),
        ("listen", "How do you prefer to hear a new release?", "Full album in order", "Pick a track and see where it leads"),
        ("memory", "What takes you back to a favourite song?", "Where I first heard it", "Who I shared it with"),
        ("mix", "What kind of mix would you make for someone?", "A snapshot of my favourites", "Songs I think they'd like"),
        ("walk", "What's your soundtrack on a walk?", "A familiar playlist", "Whatever I discover today"),
        ("recommend", "Which music recommendation sounds more appealing?", "An overlooked older record", "A brand-new artist"),
    ],
    "College life": [
        ("gap", "How would you spend an unexpectedly free hour on campus?", "Find a quiet spot to read", "Catch up with a friend"),
        ("fest", "Which role would you try at a college fest?", "Help put things together", "Check out different activities"),
        ("club", "Which club event would you visit first?", "A short workshop", "An open showcase"),
        ("study", "What kind of study break works better for you?", "A short lap outside", "A snack with company"),
        ("elective", "What would you pick as a surprise elective?", "Something creative", "Something hands-on"),
        ("campus", "What makes a campus memory last?", "An ordinary day that turned fun", "An event I planned for"),
    ],
    "Social preferences": [
        ("hangout", "What kind of hangout would you pick?", "A few friends at one table", "A bigger group with things to do"),
        ("host", "What would bring you to a get-together?", "A familiar face", "An interesting activity"),
        ("friends", "Where is it easier for you to meet new people?", "While doing something together", "During a one-on-one chat"),
        ("invite", "Which kind of invitation feels more comfortable?", "A plan with clear details", "A casual invitation with room to decide"),
        ("chat", "How do you prefer to stay in touch with friends?", "An ongoing group chat", "Separate catch-ups"),
        ("game", "What would you play at a small gathering?", "A team game", "A collaborative puzzle"),
    ],
    "Ambitions": [
        ("start", "How do you like to start a personal project?", "Sketch the plan", "Make a rough first version"),
        ("skill", "What would you spend a free month learning?", "A practical skill", "A creative skill"),
        ("goal", "How do you prefer to set a goal?", "One clear milestone", "A regular habit"),
        ("spark", "Where do your best project ideas come from?", "Trying things on my own", "Talking an idea through"),
        ("feedback", "When do you prefer to get feedback?", "While the idea is still rough", "Once I've tried it myself"),
        ("progress", "What kind of progress feels better?", "Finishing one big thing", "Building small things regularly"),
    ],
    "Humour": [
        ("laugh", "What's more likely to get you laughing?", "A deadpan comment", "A long, ridiculous story"),
        ("puns", "Which would you send to a friend?", "An awful pun", "A very specific meme"),
        ("show", "What kind of comedy do you reach for?", "A familiar sitcom", "An improvised sketch"),
        ("inside", "How does an inside joke usually start?", "Someone misheard something", "Something went amusingly wrong"),
        ("caption", "What kind of caption would you write?", "One perfectly dry line", "A strangely detailed explanation"),
        ("costume", "Which group costume idea would you pick?", "Matching absurd props", "A clever theme with easy outfits"),
    ],
    "Date preferences": [
        ("planning", "Which first-date plan feels more like you?", "Pick something ahead of time", "Choose something together that day"),
        ("coffee", "What would you pick for a short date?", "Coffee and conversation", "A walk and a snack"),
        ("activity", "Which date would you rather try?", "Learn a new activity together", "Take turns showing off a favourite"),
        ("weather", "What's your preferred backup for a rainy date?", "A board game indoors", "Find a cosy place for dessert"),
        ("pace", "What pace sounds good for a first date?", "A quick meet with room to extend", "An unhurried afternoon"),
        ("split", "How would you put together an afternoon date?", "One activity and a meal", "A few small stops"),
    ],
}

# Two choices are optional for Rapid Fire. With one question string, use short text.
RAPID = {
    "Funny": [
        ("lecture", "What would the title of a lecture about your day be?"),
        ("motto", "What would your least useful life motto be?"),
        ("museum", "What ordinary object from your desk belongs in a museum?"),
        ("mascot", "Pick a fictional team mascot.", "A very earnest pigeon", "A slowly applauding tortoise"),
        ("habit", "What's a harmless habit that looks odd without context?"),
        ("kitchen", "What utensil would make the funniest musical instrument?"),
        ("award", "What tiny achievement deserves an unnecessarily large trophy?"),
    ],
    "College": [
        ("workshop", "What workshop would you attend even without an attendance credit?"),
        ("hour", "Choose a one-hour break.", "Browse an exhibition", "Sit somewhere outdoors"),
        ("tool", "What's your most useful study habit?"),
        ("snack", "What's your favourite study-break snack?"),
        ("elective", "What elective would you invent for one afternoon?"),
        ("project", "Which group project sounds better?", "Make a small game", "Film a short documentary"),
        ("notice", "What notice would you put on a giant campus board for one day?"),
    ],
    "Music": [
        ("repeat", "What song would you put on repeat today?"),
        ("intro", "Pick a track to hear first.", "The shortest song", "The most curious title"),
        ("duet", "What's a song you would happily sing with a friend?"),
        ("instrument", "Which instrument would you borrow for a day?"),
        ("queue", "What sort of song belongs at the end of a long playlist?"),
        ("genre", "Which genre would you like a friend to introduce you to?"),
        ("cover", "What would go on the cover of a playlist for this week?"),
    ],
    "Food": [
        ("toast", "Which way would you top your toast?", "Sweet", "Savoury"),
        ("snack", "What snack should come in a giant bag?"),
        ("dish", "What dish would you teach someone to make?"),
        ("dessert", "Pick a dessert texture.", "Crisp and flaky", "Soft and creamy"),
        ("drink", "What would you put on a tiny café menu?"),
        ("new", "What's an ingredient you'd like to try cooking with?"),
        ("comfort", "What meal feels comforting on a rainy day?"),
    ],
    "Personality": [
        ("fix", "What's a little thing you like to make or fix?"),
        ("collect", "What would you collect if space didn't matter?"),
        ("reward", "Pick a small reward for finishing something.", "A favourite snack", "An hour to myself"),
        ("joy", "What ordinary thing made you smile this week?"),
        ("learn", "What surprisingly specific thing would you love to learn?"),
        ("reading", "What topic makes you stop scrolling and read?"),
    ],
    "Dating": [
        ("icebreaker", "What's a question you'd enjoy hearing on a first date?"),
        ("date", "Choose a date activity.", "Try a new café", "Browse a bookshop"),
        ("plan", "What small detail makes a date feel thoughtful?"),
        ("laugh", "What's a harmless way to make you laugh?"),
        ("walk", "What's a good conversation topic for a long walk together?"),
        ("celebrate", "Pick a small celebration.", "Cake to share", "A trip somewhere new"),
    ],
    "Hypothetical": [
        ("hour", "What skill would you borrow for exactly an hour?"),
        ("door", "Pick what a mystery door opens onto.", "A room full of books", "A room full of instruments"),
        ("postcard", "What would you put on a postcard from the moon?"),
        ("weather", "What new kind of weather would you invent?"),
        ("store", "What would you sell in a shop that only opens for ten minutes?"),
        ("sound", "Which sound would you turn into a doorbell?"),
    ],
    "Random": [
        ("colour", "What's a colour name that should also be a band name?"),
        ("button", "Pick a button for ordinary life.", "Instantly untangle cables", "Always find the right lid"),
        ("advice", "What's one small bit of advice you actually use?"),
        ("word", "What word is especially fun to say?"),
        ("pocket", "What object should every backpack have a pocket for?"),
        ("ending", "What's a good way to end a busy day?"),
    ],
}

RATHER = {
    "Everyday": [
        ("keys", "Never misplace your keys", "Never tangle your earphones"),
        ("cup", "A perfect mug for every drink", "A perfect plate for every snack"),
        ("window", "Always get the window seat", "Always have a place to stretch your legs"),
        ("rain", "Walk under light rain", "Sit by an open window during a storm"),
        ("quiet", "A quiet rooftop evening", "A crowded street festival"),
        ("tomorrow", "Know when it will rain", "Know how crowded a place will be"),
        ("weather", "A whole week of spring mornings", "A whole week of autumn evenings"),
        ("nap", "The perfect ten-minute nap", "A spare hour each morning"),
        ("pockets", "One pocket that always fits a book", "One water bottle that never leaks"),
        ("map", "Never take a wrong turn", "Always find an interesting detour"),
    ],
    "Campus": [
        ("fest", "Design a small festival poster", "Choose the music for the opening"),
        ("class", "An extra hour in a makerspace", "An extra hour in a library"),
        ("break", "A badminton break", "A board game break"),
        ("club", "Try a club you've never heard of", "Teach a skill at a club you like"),
        ("show", "Host a small showcase", "Make something to display at one"),
        ("workshop", "Build a tiny robot", "Make a hand-bound notebook"),
        ("seat", "Study next to a sunny window", "Study in a quiet courtyard"),
        ("quiz", "Enter a quiz with a friend", "Solve a scavenger hunt with a friend"),
        ("book", "Find a note in a library book", "Find a hidden doodle on a campus map"),
        ("start", "Arrive early and explore", "Arrive on time with the perfect snack"),
    ],
    "Music and food": [
        ("tickets", "Unlimited concert tickets", "Unlimited travel tickets"),
        ("choose", "Always choose the music", "Always choose the food"),
        ("album", "Hear an album with the artist explaining each track", "Hear an album played live from start to finish"),
        ("menu", "A menu with only familiar favourites", "A menu with one new thing every day"),
        ("cook", "Learn to bake good bread", "Learn to make great soup"),
        ("sound", "A record shop you can browse after hours", "A tiny café that plays excellent music"),
        ("food", "Make a great dish with a friend", "Order something neither of you has tried"),
        ("duet", "Play a song with a friend", "Pick songs for a tiny radio show"),
        ("queue", "A playlist of forgotten songs you loved", "A playlist of wonderful songs you've never heard"),
        ("plate", "A picnic with good sandwiches", "A café table with great pastries"),
    ],
    "Adventure": [
        ("road", "A spontaneous road trip", "A perfectly planned vacation"),
        ("room", "Sleep in a houseboat", "Sleep in a small treehouse"),
        ("market", "Spend the afternoon at a craft market", "Spend the afternoon exploring a museum"),
        ("water", "Learn to paddle a kayak", "Learn to navigate by the stars"),
        ("views", "Watch the sun rise from a train", "Watch the sun set from a hill"),
        ("city", "Find a tiny bookshop in an unfamiliar town", "Find a great street-food stall"),
        ("route", "Travel the same favourite route every year", "Take a different route every time"),
        ("week", "Spend a week by the sea", "Spend a week in the hills"),
        ("detour", "A detour to a garden", "A detour to a public art installation"),
        ("souvenir", "Bring home a useful handmade object", "Bring home a book you found while travelling"),
    ],
    "Playful": [
        ("wardrobe", "Always have the right costume for a theme party", "Always have a story that fits the moment"),
        ("skill", "Be able to identify any bird call", "Be able to identify any instrument by sound"),
        ("time", "Pause time to finish a book", "Rewind one unexpectedly fun afternoon"),
        ("item", "A notebook that never runs out of pages", "A pen with any ink colour you can imagine"),
        ("office", "An answering machine for your thoughts", "A calendar that remembers every good idea"),
        ("film", "A comedy about your worst cooking experiment", "A documentary about your most niche interest"),
        ("animal", "A cat that judges your playlists", "A dog that picks your walking routes"),
        ("swap", "Trade hobbies with a friend for a day", "Teach each other two tiny skills"),
        ("prize", "Win a lifetime supply of your favourite stationery", "Win free cinema snacks for a year"),
        ("lamp", "A lamp that changes colour with the music", "A chair that's always exactly the right temperature"),
    ],
    "Dates": [
        ("talk", "A date with someone who's quick to make you laugh", "A date with a great storyteller"),
        ("afternoon", "A first date over coffee", "A first date at a street fair"),
        ("creative", "Make imperfect pottery together", "Take turns drawing each other's favourite snack"),
        ("walk", "A slow walk with a great conversation", "A short outing to try a new skill"),
        ("plan", "A familiar activity with someone new", "A new activity you both learn together"),
        ("music", "Swap one meaningful song on a date", "Pick a short playlist for the next one"),
    ],
}

DATE_OPTIONS = {
    "activity": ("Activity", ("Coffee", "Campus walk", "Movie", "Bookstore", "Board games", "Badminton",
                              "Live music", "Picnic", "Dessert", "Study and coffee", "Art workshop")),
    "food": ("Food", ("No food plans", "Café snacks", "Vegetarian meal", "Dessert", "Bring our own snacks")),
    "budget": ("Budget per person", ("Free", "Under ₹200", "₹200–500", "₹500–1,000", "Flexible budget")),
    "setting": ("Setting", ("Indoor", "Outdoor", "Either setting")),
    "duration": ("Duration", ("About 30 minutes", "About an hour", "A couple of hours")),
    "time": ("Time of day", ("Morning", "Afternoon", "Early evening")),
    "mood": ("Vibe", ("Relaxed", "Playful", "Creative", "Active", "Good conversation")),
}

FAVOURITES = {
    "artist": ("Artist", ("A. R. Rahman", "Lata Mangeshkar", "Adele", "Daft Punk", "The Beatles")),
    "song": ("Song", ("Here Comes the Sun", "Chaiyya Chaiyya", "Clair de lune", "Rolling in the Deep")),
    "movie": ("Movie", ("The Lunchbox", "Spirited Away", "Arrival", "The Princess Bride")),
    "food": ("Food", ("Dosa", "Pasta", "Momos", "Sandwich", "Ice cream")),
    "cuisine": ("Cuisine", ("South Indian", "Punjabi", "Italian", "Mexican", "Thai")),
    "hobby": ("Hobby", ("Reading", "Baking", "Drawing", "Photography", "Gardening", "Gaming")),
    "sport": ("Sport", ("Badminton", "Cricket", "Basketball", "Football", "Swimming")),
    "season": ("Season", ("Summer", "Monsoon", "Autumn", "Winter", "Spring")),
    "travel": ("Travel preference", ("Train trips", "Hill towns", "Sea coast", "Big cities", "Quiet villages")),
    "weekend": ("Ideal weekend", ("A good book", "Time outdoors", "Music with friends", "A creative project", "A long breakfast")),
}


def question_bank(kind: str, campus: bool) -> list[dict]:
    library = {"vibe": VIBE, "rapid": RAPID, "rather": RATHER}[kind]
    questions = []
    for category, items in library.items():
        if campus and category in {"Dating", "Dates"}:
            continue
        for key, *content in items:
            prompt, options = ("Which would you rather choose?", content) if kind == "rather" else (content[0], content[1:])
            questions.append({"id": f"{kind}:{category.lower().replace(' ', '-')}:{key}", "category": category,
                              "prompt": prompt, "options": options})
    return questions


def menus(library: dict) -> list[dict]:
    return [{"id": key, "label": label, "options": list(options)} for key, (label, options) in library.items()]


def snapshot(kind: str, count: int, campus: bool, recent_ids: set[str]) -> dict:
    content = {"version": CONTENT_VERSION}
    if kind in {"vibe", "rapid", "rather"}:
        questions = question_bank(kind, campus)
        SystemRandom().shuffle(questions)
        unseen = [question for question in questions if question["id"] not in recent_ids]
        recent = [question for question in questions if question["id"] in recent_ids]
        content["questions"] = (unseen + recent)[:count]
    elif kind == "date":
        content["menus"] = menus(DATE_OPTIONS)
    elif kind == "favourite":
        content["menus"] = menus(FAVOURITES)
    elif kind == "aux":
        shuffled = list(AUX_THEMES)
        SystemRandom().shuffle(shuffled)
        unseen = [theme for theme in shuffled if theme["id"] not in recent_ids]
        content["questions"] = (unseen + [theme for theme in shuffled if theme["id"] in recent_ids])[:count]
        content["themes"] = AUX_THEMES
    elif kind == "roulette":
        content.update(menus=ROULETTE_MENUS, library_version=LIBRARY_VERSION)
    return content
