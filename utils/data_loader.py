"""
Data loading helpers for FitFindr.

Everything that reads from the ``data/`` folder lives here so the tools and the
agent never have to know where the files are or how they're shaped on disk.
The JSON files are read once and cached in module-level variables — this mirrors
how a real service would load its catalog into memory at startup.
"""

import json
import os

# Resolve the data folder relative to the project root (one level up from utils/)
# so the loaders work no matter what the current working directory is.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DATA_PATH = os.path.join(_PROJECT_ROOT, "data")

# Module-level caches. Loaded lazily the first time they're requested.
_listings_cache = None
_wardrobe_schema_cache = None


def load_listings() -> list:
    """
    Return the full list of mock clothing listings.

    Each listing is a dict with keys: id, title, description, category,
    style_tags, brand, color, sizes, price.

    The catalog is cached after the first read.
    """
    global _listings_cache
    if _listings_cache is None:
        with open(os.path.join(_DATA_PATH, "listings.json"), encoding="utf-8") as f:
            _listings_cache = json.load(f)
    # Return a shallow copy so callers can't accidentally mutate the cache.
    return list(_listings_cache)


def _load_wardrobe_file() -> dict:
    """Read and cache the raw wardrobe_schema.json contents."""
    global _wardrobe_schema_cache
    if _wardrobe_schema_cache is None:
        with open(os.path.join(_DATA_PATH, "wardrobe_schema.json"), encoding="utf-8") as f:
            _wardrobe_schema_cache = json.load(f)
    return _wardrobe_schema_cache


def load_wardrobe_schema() -> dict:
    """Return the JSON schema describing a single wardrobe item."""
    return _load_wardrobe_file().get("item_schema", {})


def load_example_wardrobe() -> list:
    """
    Return the example wardrobe (a list of item dicts) bundled with the project.

    The Gradio app and the standalone agent demo use this as the user's default
    wardrobe so suggest_outfit() always has something realistic to work with.
    """
    return list(_load_wardrobe_file().get("example_wardrobe", []))
