"""Deterministic synthetic catalog generator.

All data is invented in this file and expanded with a fixed seed, so the
catalog is byte stable across runs and contains no real products, people, or
credentials. The generator also produces evaluation queries with known
relevant categories for offline relevance checks.
"""

import random

SEED = 20261229

_CATEGORIES = {
    "audio": (["wireless headphones", "studio earbuds", "portable speaker",
               "noise cancelling headset", "vinyl turntable"],
              ["bluetooth", "battery", "sound", "bass", "microphone"]),
    "outdoors": (["trail running shoes", "insulated rain jacket",
                  "compact camping tent", "carbon trekking poles",
                  "solar lantern"],
                 ["waterproof", "lightweight", "grip", "warmth", "durable"]),
    "kitchen": (["cast iron skillet", "espresso maker", "ceramic knife set",
                 "bamboo cutting board", "electric kettle"],
                ["cooking", "steel", "easy clean", "compact", "heat"]),
    "office": (["ergonomic desk chair", "standing desk frame",
                "mechanical keyboard", "monitor light bar", "laptop stand"],
               ["comfort", "adjustable", "quiet", "aluminium", "cable"]),
    "fitness": (["adjustable dumbbell", "yoga mat pro", "resistance band set",
                 "heart rate watch", "foam roller"],
                ["strength", "recovery", "tracking", "grip", "portable"]),
}

_BRANDS = ["Northwind", "Alder", "Kite", "Marble", "Juniper", "Cobalt",
           "Harbor", "Willow", "Summit", "Ember"]
_QUALIFIERS = ["everyday", "pro", "lite", "max", "classic", "sport", "urban",
               "studio"]


def generate_catalog(count=60):
    rng = random.Random(SEED)
    documents = []
    categories = sorted(_CATEGORIES)
    for index in range(count):
        category = categories[index % len(categories)]
        titles, words = _CATEGORIES[category]
        title = "%s %s %s" % (rng.choice(_BRANDS), rng.choice(titles),
                              rng.choice(_QUALIFIERS))
        body_words = [rng.choice(words) for _ in range(14)]
        body = " ".join(body_words) + " designed for daily use and easy care"
        tags = sorted(rng.sample(words, 3))
        documents.append({
            "id": "doc-%03d" % (index + 1),
            "title": title,
            "body": body,
            "category": category,
            "tags": tags,
            "price_cents": rng.randrange(999, 49999, 100),
            "popularity": rng.randrange(1, 1000),
            "updated_day": rng.randrange(0, 120),
        })
    return {"seed": SEED, "documents": documents}


def category_names():
    return sorted(_CATEGORIES)


def category_profile(category):
    titles, words = _CATEGORIES[category]
    return {"category": category, "titles": list(titles),
            "words": list(words)}


def generate_queries():
    """Evaluation queries paired with the category they should surface."""
    queries = []
    for category in sorted(_CATEGORIES):
        titles, words = _CATEGORIES[category]
        queries.append({"query": titles[0], "category": category})
        queries.append({"query": "%s %s" % (words[0], words[1]),
                        "category": category})
    return queries


def catalog_summary(catalog=None):
    catalog = catalog or generate_catalog()
    documents = catalog["documents"]
    per_category = {}
    for doc in documents:
        per_category[doc["category"]] = per_category.get(
            doc["category"], 0) + 1
    return {"seed": catalog.get("seed"), "documents": len(documents),
            "categories": dict(sorted(per_category.items()))}


if __name__ == "__main__":
    import json
    print(json.dumps(generate_catalog(), indent=2, sort_keys=True))
