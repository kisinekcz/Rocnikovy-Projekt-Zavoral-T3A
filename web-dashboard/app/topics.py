"""Topic taxonomy and rule-based topic inference.

The taxonomy (names + descriptions) is the single source of truth. The rule engine below
is the cheap, always-available classifier; the local-AI pass planned later writes into the
same categories with origin='ai'. Manual labels (origin='manual') always win.
"""
import re

TOPIC_DESCRIPTIONS = {
    "Science": "Věda, vesmír, výzkum, objevy",
    "Relationships": "Vztahy, přátelství, rodina, komunikace",
    "Technology": "Technologie, software, programování, zařízení, AI",
    "Humor": "Vtipy, memes, scénky, výzvy",
    "Psychology": "Návyky, motivace, emoce, duševní pohoda",
    "Lifestyle": "Denní rutina, zdraví, móda, domov, práce",
    "Gaming": "Videohry, Minecraft, streamy, herní kultura",
    "Sports": "Sport, fitness, tréninky, zápasy",
    "Animals": "Zvířata, mazlíčci, příroda",
    "Music": "Hudba, písně, zpěv, hudebníci",
    "Food": "Jídlo, vaření, recepty, restaurace",
    "Cars": "Auta, motorky, modely, tuning",
    "Travel": "Cestování, místa, města, příroda",
    "Art": "Kresba, design, animace, tvorba",
}

TOPIC_RULES = {
    "Science": [
        "science", "astronomy", "space", "planet", "universe", "research", "experiment",
        "physics", "galaxy", "cosmos", "stars", "scientific", "discovery", "exploration",
        "věda", "vesmír", "planeta", "experiment", "fyzika", "objev",
    ],
    "Relationships": [
        "friend", "friends", "relationship", "communication", "family", "love", "friendship",
        "conflict", "connection", "empathy", "support", "bond", "partner", "dating", "social", "trust",
        "couple", "couplegoal", "přítel", "přítelkyně", "kamarád", "rodina", "láska", "vztah",
    ],
    "Technology": [
        "python", "software", "coding", "technology", "ai", "computer", "app", "digital",
        "algorithm", "automation", "data", "system", "tech", "device", "platform", "internet",
        "oakley meta", "smart glasses", "calculator", "gadget", "robot", "iphone", "android",
        "počítač", "technologie", "programování",
    ],
    "Humor": [
        "funny", "humor", "joke", "laugh", "comedy", "meme", "sketch", "sarcasm", "irony", "playful",
        "prank", "challenge", "desafio", "pegadinha", "brincadeira", "memes", "vtip", "srandička",
    ],
    "Psychology": [
        "habit", "habits", "motivation", "mindset", "behavior", "mental", "psychology",
        "focus", "discipline", "stress", "emotion", "wellbeing", "well-being", "anxiety",
        "burnout", "recovery", "mindfulness", "selfcare", "self-care", "overthinking",
        "therapy", "coping", "resilience", "boundaries", "calm", "alertness",
        "overwhelmed", "exhausted", "exhaustion", "drained", "pressure", "frustration",
        "restless", "nervous", "overload", "fatigue", "overstimulation", "emotional",
    ],
    "Lifestyle": [
        "routine", "school", "study", "health", "sleep", "lifestyle", "daily", "work",
        "home", "organize", "planning", "time", "wellness", "balance", "workday",
        "recovery", "habits", "productivity", "rest", "wellbeing", "well-being",
        "fashion", "clothes", "shirt", "clothing", "outfit", "škola", "domov", "móda",
    ],
    "Gaming": [
        "minecraft", "gaming", "game", "games", "gamer", "gameplay", "roblox", "fortnite",
        "playstation", "xbox", "nintendo", "steam", "speedrun", "twitch", "hra", "hry", "hraní",
    ],
    "Sports": [
        "sport", "sports", "football", "soccer", "basketball", "tennis", "gym", "workout",
        "fitness", "training", "ski", "skiing", "snowboard", "skate", "skateboard", "hockey",
        "fotbal", "hokej", "trénink", "cvičení",
    ],
    "Animals": [
        "cat", "cats", "kitten", "dog", "dogs", "puppy", "pet", "pets", "bunny", "rabbit",
        "animal", "animals", "bird", "horse", "duck", "wildlife", "kočka", "kočky", "pes", "zvíře",
    ],
    "Music": [
        "music", "song", "songs", "singer", "singing", "guitar", "piano", "rapper", "rap",
        "concert", "band", "remix", "cover", "hudba", "písnička", "zpěv",
    ],
    "Food": [
        "recipe", "cooking", "food", "cook", "baking", "bake", "restaurant", "dinner", "lunch",
        "breakfast", "snack", "pizza", "burger", "dessert", "recept", "vaření", "jídlo",
    ],
    "Cars": [
        "car", "cars", "motorcycle", "motorbike", "tuning", "drift", "hotwheels", "supercar",
        "engine", "racing", "formula1", "auto", "auta", "motorka",
    ],
    "Travel": [
        "travel", "trip", "vacation", "holiday", "tourist", "city", "beach", "mountain",
        "cestování", "dovolená", "výlet",
    ],
    "Art": [
        "art", "drawing", "draw", "painting", "illustration", "digitalart", "animation",
        "animator", "design", "sketching", "kresba", "malba", "ilustrace",
    ],
}

def infer_topics_from_text(text: str, limit: int = 3):
    if not text:
        return []

    lowered = text.lower()
    emphasis_keywords = {
        "burnout", "anxiety", "stress", "therapy", "mindset", "overthinking", "coping",
        "emotion", "wellbeing", "well-being", "mental", "mindfulness", "selfcare",
        "self-care", "recovery", "resilience", "boundaries", "calm", "alertness",
        "discipline", "focus", "overwhelmed", "exhausted", "exhaustion", "drained",
        "pressure", "frustration", "restless", "nervous", "overload", "fatigue",
        "overstimulation", "emotional"
    }
    priority = {"Psychology": 2, "Relationships": 1, "Gaming": 1, "Animals": 1, "Lifestyle": -1}

    hits = []
    for topic, keywords in TOPIC_RULES.items():
        score = 0
        for keyword in keywords:
            if _keyword_matches(lowered, keyword):
                score += 2 if keyword in emphasis_keywords else 1
        if score:
            hits.append((topic, score))

    if not hits:
        return []

    hits.sort(key=lambda item: (-item[1], -priority.get(item[0], 0), item[0]))
    return [topic for topic, _ in hits[:limit]]


def _keyword_matches(text: str, keyword: str):
    phrase = r"\s+".join(re.escape(part) for part in keyword.casefold().split())
    return bool(re.search(rf"(?<!\w){phrase}(?!\w)", text, flags=re.UNICODE))


def infer_topic_from_text(text: str):
    topics = infer_topics_from_text(text, limit=1)
    return topics[0] if topics else "Neurčeno"


def filter_posts_for_dashboard(posts, topic=None, media_type=None):
    filtered = list(posts or [])

    if topic:
        topic_value = str(topic).strip().lower()
        filtered = [
            post for post in filtered
            if (
                any(str(category).strip().lower() == topic_value for category in post.get("categories", []))
                or any(str(inferred_topic).strip().lower() == topic_value for inferred_topic in infer_topics_from_text(post.get("text") or ""))
            )
        ]

    if media_type:
        media_value = str(media_type).strip().lower()
        filtered = [
            post for post in filtered
            if str(post.get("media_type") or post.get("type") or "").strip().lower() == media_value
        ]

    return filtered
