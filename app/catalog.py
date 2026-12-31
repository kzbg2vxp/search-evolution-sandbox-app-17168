"""Seed catalog loading from the fixture files shipped with the task.

The catalog is synthetic and deterministic. Loading order prefers an
explicit fixtures directory from configuration, then a fixtures folder
beside the application package, then the catalog file inside the
package itself, so the same code works in a checkout and in the
container image where fixtures are copied to a known path.
"""

import json
import os

from app.documents import category_counts, normalize_documents, price_summary
from app.errors import StorageError

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def candidate_paths(settings=None):
    paths = []
    if settings is not None and getattr(settings, "fixtures_dir", None):
        paths.append(os.path.join(settings.fixtures_dir, "catalog_seed.json"))
    env_dir = os.environ.get("FIXTURES_DIR")
    if env_dir:
        paths.append(os.path.join(env_dir, "catalog_seed.json"))
    paths.append(os.path.join(os.path.dirname(_PACKAGE_DIR),
                              "fixtures", "catalog_seed.json"))
    paths.append(os.path.join(_PACKAGE_DIR, "catalog.json"))
    seen = []
    for path in paths:
        if path not in seen:
            seen.append(path)
    return seen


def load_catalog(settings=None):
    for path in candidate_paths(settings):
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            documents = payload.get("documents", payload)
            return {"seed": payload.get("seed"),
                    "documents": normalize_documents(documents),
                    "source": os.path.basename(path)}
    raise StorageError("seed catalog fixture not found")


def seed_documents(settings=None):
    return load_catalog(settings)["documents"]


def catalog_stats(documents):
    return {
        "documents": len(documents),
        "categories": category_counts(documents),
        "prices": price_summary(documents),
        "popularity_max": max(
            (doc.get("popularity", 0) for doc in documents), default=0),
        "updated_day_max": max(
            (doc.get("updated_day", 0) for doc in documents), default=0),
    }
