"""
Tests for the three FitFindr tools.

Run from the project root:

    pytest tests/

The search_listings tests are fully deterministic (no network). The
suggest_outfit / create_fit_card tests hit the Groq API, so they are skipped
automatically when no GROQ_API_KEY is configured — that keeps the suite green
offline while still exercising the real path in CI / locally with a key.
"""

import os
import sys

import pytest

# Make sure the project root is importable when pytest is run from anywhere.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import GROQ_API_KEY  # noqa: E402
from tools import search_listings, suggest_outfit, create_fit_card  # noqa: E402
from utils.data_loader import load_example_wardrobe  # noqa: E402

# Skip marker for tests that need a live Groq key.
needs_groq = pytest.mark.skipif(
    not GROQ_API_KEY, reason="GROQ_API_KEY not set — skipping live LLM test"
)


# ──────────────────────────────────────────────────────────────────────────
# search_listings
# ──────────────────────────────────────────────────────────────────────────

def test_search_returns_list_of_matches():
    """A normal search returns a non-empty list of dict listings."""
    results = search_listings("denim jacket")
    assert isinstance(results, list)
    assert len(results) >= 1
    assert all(isinstance(item, dict) for item in results)
    # The matched item should genuinely relate to the query.
    assert any("denim" in " ".join(
        [item.get("title", ""), item.get("description", ""),
         " ".join(item.get("style_tags", []))]
    ).lower() for item in results)


def test_impossible_search_returns_empty_list():
    """A query that can't match anything returns []."""
    results = search_listings("luxury spacesuit hovercraft tuxedo")
    assert results == []


def test_price_filter_excludes_expensive_items():
    """max_price must exclude every item priced above the ceiling."""
    ceiling = 50.0
    results = search_listings("", max_price=ceiling)
    assert len(results) >= 1  # there are sub-$50 items in the catalog
    assert all(item["price"] <= ceiling for item in results)


def test_size_filter_only_returns_available_sizes():
    """Size filtering only returns items that stock the requested size."""
    results = search_listings("", size="XXL")
    # Every returned item must list XXL (or be one-size).
    for item in results:
        sizes = [str(s).upper() for s in item.get("sizes", [])]
        assert "XXL" in sizes or "OS" in sizes


# ──────────────────────────────────────────────────────────────────────────
# suggest_outfit
# ──────────────────────────────────────────────────────────────────────────

@needs_groq
def test_suggest_outfit_with_wardrobe_returns_text():
    """A normal wardrobe produces non-empty styling advice."""
    new_item = search_listings("denim jacket")[0]
    wardrobe = load_example_wardrobe()
    result = suggest_outfit(new_item, wardrobe)
    assert isinstance(result, str)
    assert len(result.strip()) > 0


@needs_groq
def test_suggest_outfit_empty_wardrobe_does_not_crash():
    """An empty wardrobe still returns a useful string instead of crashing."""
    new_item = search_listings("denim jacket")[0]
    result = suggest_outfit(new_item, [])
    assert isinstance(result, str)
    assert len(result.strip()) > 0


# ──────────────────────────────────────────────────────────────────────────
# create_fit_card
# ──────────────────────────────────────────────────────────────────────────

@needs_groq
def test_create_fit_card_returns_caption():
    """Normal input produces a non-empty caption string."""
    new_item = search_listings("denim jacket")[0]
    outfit = "Vintage denim jacket over a white tee with black jeans and sneakers."
    caption = create_fit_card(outfit, new_item)
    assert isinstance(caption, str)
    assert len(caption.strip()) > 0


def test_create_fit_card_empty_outfit_returns_error():
    """An empty outfit returns a helpful error string WITHOUT calling the API."""
    caption = create_fit_card("", {"title": "Some item"})
    assert isinstance(caption, str)
    assert caption.startswith("⚠️")
    assert "outfit" in caption.lower()
