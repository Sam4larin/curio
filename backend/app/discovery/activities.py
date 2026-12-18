import random


class ActivityUnavailable(Exception):
    """Raised when no suitable new activity is available."""


CURATED_ACTIVITIES = [
    # HISTORY
    {
        "id": "history-everyday-object",
        "category": "history",
        "title": "Investigate the history of an everyday object",
        "introduction": (
            "Choose an everyday object and discover how it came to exist, "
            "how it changed over time and how people used it in the past."
        ),
        "materials": ["An everyday object", "Internet access or reference books"],
        "steps": [
            "Choose an object such as a toothbrush, wristwatch or suitcase.",
            "Find out when its earliest known version appeared.",
            "Discover who developed or popularised it.",
            "Find two ways its design has changed.",
            "Write down the most surprising thing you discovered.",
        ],
        "estimated_minutes": 20,
    },
    {
        "id": "history-local-timeline",
        "category": "history",
        "title": "Build a five-event historical timeline",
        "introduction": (
            "Explore a historical event, civilisation or invention by "
            "putting five important developments in chronological order."
        ),
        "materials": ["Paper or a notes application", "Reference sources"],
        "steps": [
            "Choose a historical subject.",
            "Find five important events connected to it.",
            "Record the date and a one-sentence explanation of each event.",
            "Arrange the events from earliest to latest.",
            "Identify which event changed the subject most significantly.",
        ],
        "estimated_minutes": 25,
    },

    # SCIENCE
    {
        "id": "science-paper-helicopter",
        "category": "science",
        "title": "Build and test a paper helicopter",
        "introduction": (
            "Make a small paper helicopter and investigate how changing "
            "its design affects the way it falls and spins."
        ),
        "materials": ["Paper", "Scissors", "Paper clips", "Ruler"],
        "steps": [
            "Cut a narrow strip of paper.",
            "Cut two vertical sections at the top to form rotor blades.",
            "Fold the two blades in opposite directions.",
            "Fold the bottom upward and secure it with a paper clip.",
            "Drop it from a safe, consistent height.",
            "Change one design feature and compare how it falls.",
        ],
        "estimated_minutes": 15,
    },
    {
        "id": "science-shadow-observation",
        "category": "science",
        "title": "Observe how shadows change",
        "introduction": (
            "Investigate how the position and length of a shadow change "
            "as the Sun appears to move across the sky."
        ),
        "materials": ["A stationary object", "Paper", "Pencil", "Clock"],
        "steps": [
            "Place a small object where sunlight reaches it.",
            "Trace its shadow and record the time.",
            "Repeat the observation later in the day.",
            "Compare the direction and length of the shadows.",
            "Explain what this reveals about the Sun's apparent movement.",
        ],
        "estimated_minutes": 20,
    },

    # GEOGRAPHY
    {
        "id": "geography-river-journey",
        "category": "geography",
        "title": "Follow a river from its source to the sea",
        "introduction": (
            "Pick a major river and trace its journey through different "
            "landscapes, settlements and countries."
        ),
        "materials": ["A map or digital map", "Paper or notes application"],
        "steps": [
            "Choose a major river.",
            "Find where it begins.",
            "Trace its route and identify the countries or regions it crosses.",
            "Find three important places along its route.",
            "Locate where it eventually flows.",
        ],
        "estimated_minutes": 20,
    },
    {
        "id": "geography-memory-map",
        "category": "geography",
        "title": "Draw a map from memory",
        "introduction": (
            "Test how well you understand the geography of a familiar "
            "place by drawing its layout without looking at a map."
        ),
        "materials": ["Paper", "Pencil", "A reference map for checking"],
        "steps": [
            "Choose your neighbourhood, city or country.",
            "Draw its major roads, rivers, landmarks or neighbouring areas.",
            "Mark places you are unsure about with question marks.",
            "Compare your drawing with a reference map.",
            "Add three geographical details you had forgotten.",
        ],
        "estimated_minutes": 15,
    },

    # CULTURE
    {
        "id": "culture-greeting-explorer",
        "category": "culture",
        "title": "Learn greetings from three cultures",
        "introduction": (
            "Explore how people greet one another in three different "
            "languages or cultural settings."
        ),
        "materials": ["Internet access or language reference materials"],
        "steps": [
            "Choose three languages from different regions.",
            "Find a common greeting in each language.",
            "Learn how to pronounce each greeting.",
            "Find out whether greeting customs differ by age, setting or familiarity.",
            "Practise saying the greetings.",
        ],
        "estimated_minutes": 15,
    },
    {
        "id": "culture-festival-guide",
        "category": "culture",
        "title": "Create a guide to an unfamiliar festival",
        "introduction": (
            "Explore a festival from another part of the world and "
            "discover the traditions and history behind it."
        ),
        "materials": ["Internet access or reference materials", "Notes application"],
        "steps": [
            "Choose a festival you know little about.",
            "Find out where and when it is celebrated.",
            "Research its origins and meaning.",
            "Identify three distinctive traditions associated with it.",
            "Write a short guide explaining why people celebrate it.",
        ],
        "estimated_minutes": 20,
    },

    # FOOD
    {
        "id": "food-label-detective",
        "category": "food",
        "title": "Become a food-label detective",
        "introduction": (
            "Investigate the information printed on packaged foods "
            "and learn what ingredients and nutritional labels reveal."
        ),
        "materials": ["Two packaged food items", "Their ingredient labels"],
        "steps": [
            "Choose two packaged foods.",
            "Compare their ingredient lists.",
            "Identify their main ingredients.",
            "Compare their nutritional information per 100 grams.",
            "Write down three differences you had not noticed before.",
        ],
        "estimated_minutes": 15,
    },
    {
        "id": "food-spice-explorer",
        "category": "food",
        "title": "Explore the aromas of three spices",
        "introduction": (
            "Compare familiar spices and discover how different ingredients "
            "contribute to the flavour and aroma of food."
        ),
        "materials": ["Three familiar food-safe spices", "Small containers"],
        "steps": [
            "Choose three spices you already have.",
            "Observe their appearance and smell each one.",
            "Describe the differences in their aromas.",
            "Find out which regions commonly use each spice.",
            "Identify a dish in which each spice is used.",
        ],
        "estimated_minutes": 15,
    },

    # LITERATURE
    {
        "id": "literature-folktale-retelling",
        "category": "literature",
        "title": "Retell a traditional story from another perspective",
        "introduction": (
            "Choose a traditional story and rewrite a small part from "
            "the perspective of a different character."
        ),
        "materials": ["A folktale or short story", "Paper or notes application"],
        "steps": [
            "Choose a traditional story you know.",
            "Select a character other than the main character.",
            "Imagine how that character experienced the events.",
            "Rewrite one scene from their point of view.",
            "Compare how the new perspective changes the story.",
        ],
        "estimated_minutes": 25,
    },
    {
        "id": "literature-six-sentence-story",
        "category": "literature",
        "title": "Write a story in six sentences",
        "introduction": (
            "Create a complete short story using only six sentences. "
            "The challenge is to introduce a character, create a problem "
            "and reach an interesting ending."
        ),
        "materials": ["Paper or notes application"],
        "steps": [
            "Invent a main character.",
            "Give the character an unusual problem.",
            "Describe what they do to solve it.",
            "Introduce an unexpected complication.",
            "Resolve the situation.",
            "End with a surprising or memorable sentence.",
        ],
        "estimated_minutes": 15,
    },

    # SPORTS
    {
        "id": "sports-coordination-sequence",
        "category": "sports",
        "title": "Try a simple coordination challenge",
        "introduction": (
            "Practise a short sequence of coordinated movements and "
            "see how repetition improves your accuracy."
        ),
        "materials": ["A clear, non-slip space"],
        "steps": [
            "Stand on a stable, clear surface.",
            "Try a simple sequence: step forward, step sideways and return.",
            "Repeat the sequence slowly five times.",
            "Gradually increase the speed while maintaining control.",
            "Notice which movement requires the most concentration.",
        ],
        "estimated_minutes": 10,
    },
    {
        "id": "sports-target-accuracy",
        "category": "sports",
        "title": "Create a simple accuracy challenge",
        "introduction": (
            "Turn a safe everyday activity into a small accuracy challenge "
            "and see whether you can improve your score."
        ),
        "materials": ["Soft paper balls", "A wastepaper basket"],
        "steps": [
            "Place a wastepaper basket in a clear space.",
            "Choose a comfortable throwing distance.",
            "Make five soft paper balls.",
            "Try to land them inside the basket.",
            "Record your score and repeat from a slightly different distance.",
        ],
        "estimated_minutes": 10,
    },

    # TECHNOLOGY
    {
        "id": "technology-object-breakdown",
        "category": "technology",
        "title": "Investigate how an everyday mechanism works",
        "introduction": (
            "Choose an everyday object and investigate the mechanism "
            "that allows it to perform its function."
        ),
        "materials": ["An everyday mechanical object", "Notes application"],
        "steps": [
            "Choose an object such as a zipper, stapler or hand-operated can opener.",
            "Observe its moving parts.",
            "Identify what happens when you operate it.",
            "Research the mechanical principles behind it.",
            "Explain its operation in simple steps without taking it apart.",
        ],
        "estimated_minutes": 20,
    },
    {
        "id": "technology-paper-interface",
        "category": "technology",
        "title": "Design a paper prototype for an app",
        "introduction": (
            "Practise product design by sketching the screens of a simple "
            "app and showing how someone would move through it."
        ),
        "materials": ["Paper", "Pencil"],
        "steps": [
            "Choose a simple problem an app could help solve.",
            "Sketch its home screen.",
            "Draw two additional screens.",
            "Show where a user would tap to move between screens.",
            "Ask someone to follow your paper prototype and note where they get confused.",
        ],
        "estimated_minutes": 25,
    },

    # PSYCHOLOGY
    {
        "id": "psychology-memory-palace",
        "category": "psychology",
        "title": "Try the memory palace technique",
        "introduction": (
            "Explore a traditional memory technique that connects "
            "information to familiar locations."
        ),
        "materials": ["A list of ten unrelated words", "Paper"],
        "steps": [
            "Write down ten unrelated words.",
            "Picture a familiar route through your home.",
            "Place each word mentally at a different location along the route.",
            "Close the list and mentally walk through the route.",
            "Try recalling all ten words in order.",
        ],
        "estimated_minutes": 15,
    },
    {
        "id": "psychology-attention-switch",
        "category": "psychology",
        "title": "Test your attention with a switching challenge",
        "introduction": (
            "Try switching between two simple tasks and observe how "
            "changing attention affects your speed and accuracy."
        ),
        "materials": ["Paper", "Pen", "Timer"],
        "steps": [
            "Write the numbers 1 to 10 in a row.",
            "Below them, write the letters A to J.",
            "First, read the numbers in order and time yourself.",
            "Next, alternate between numbers and letters: 1, A, 2, B and so on.",
            "Compare the two times and note any mistakes.",
        ],
        "estimated_minutes": 10,
    },

    # ARTS
    {
        "id": "arts-three-style-study",
        "category": "arts",
        "title": "Draw one object in three artistic styles",
        "introduction": (
            "Explore how artistic styles change the way the same object "
            "can be represented."
        ),
        "materials": ["Paper", "Pencil", "Coloured pens or pencils"],
        "steps": [
            "Choose a simple object near you.",
            "Draw it realistically.",
            "Draw it again using only geometric shapes.",
            "Draw it a third time using exaggerated proportions.",
            "Compare how each style changes the impression of the object.",
        ],
        "estimated_minutes": 20,
    },
    {
        "id": "arts-pattern-maker",
        "category": "arts",
        "title": "Create a repeating geometric pattern",
        "introduction": (
            "Explore symmetry, repetition and visual rhythm by designing "
            "a simple pattern that can extend across a page."
        ),
        "materials": ["Paper", "Pencil", "Ruler", "Colouring materials"],
        "steps": [
            "Draw a small geometric shape.",
            "Repeat it several times across a row.",
            "Change its orientation or position in the next row.",
            "Introduce a second shape or colour.",
            "Continue until you have filled a small section of the page.",
        ],
        "estimated_minutes": 20,
    },

    # BUSINESS
    {
        "id": "business-queue-observation",
        "category": "business",
        "title": "Observe how a queue works",
        "introduction": (
            "Explore the small operational decisions that affect waiting "
            "times and customer experience in an everyday service."
        ),
        "materials": ["A public place with a visible queue", "Notes application"],
        "steps": [
            "Choose a safe public setting where queues naturally form.",
            "Observe how people join and leave the queue without recording identities.",
            "Notice whether there is one queue or several.",
            "Identify one thing that makes the process smooth or frustrating.",
            "Suggest one change that could improve the experience.",
        ],
        "estimated_minutes": 15,
    },
    {
        "id": "business-value-proposition",
        "category": "business",
        "title": "Design a value proposition for an ordinary object",
        "introduction": (
            "Practise business thinking by identifying a problem an "
            "ordinary object solves and imagining how it could serve "
            "a different group of people."
        ),
        "materials": ["An everyday object", "Paper or notes application"],
        "steps": [
            "Choose an ordinary object.",
            "Identify the main problem it solves.",
            "Think of a group of people who use it.",
            "Imagine a new group that could benefit from it.",
            "Write one sentence explaining the value your improved product offers.",
        ],
        "estimated_minutes": 20,
    },
]


def find_curated_activity(
    category: str,
    existing_topic_keys: set[str] | None = None,
) -> dict:
    """Return one random curated activity for a category or wildcard."""

    existing_topic_keys = existing_topic_keys or set()

    category = str(category).strip().lower()

    if category == "wildcard":
        activities = CURATED_ACTIVITIES
    else:
        activities = [
            activity
            for activity in CURATED_ACTIVITIES
            if activity["category"] == category
        ]

    if not activities:
        raise ActivityUnavailable(
            f"No curated activities are configured for '{category}'."
        )

    candidates = [
        activity
        for activity in activities
        if f"activity:{activity['id']}" not in existing_topic_keys
    ]

    if not candidates:
        raise ActivityUnavailable(
            "No new curated activities are currently available."
        )

    selected = dict(random.choice(candidates))

    selected["topic_key"] = f"activity:{selected['id']}"

    return selected