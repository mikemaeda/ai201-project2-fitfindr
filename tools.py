"""
FitFindr tools.

Three tools power the FitFindr workflow:

  1. search_listings(description, size, max_price)
       Deterministic, local search over the mock listings catalog. No LLM.

  2. suggest_outfit(new_item, wardrobe)
       Uses Groq's llama-3.3-70b-versatile to recommend how to style a found
       item using pieces the user already owns.

  3. create_fit_card(outfit, new_item)
       Uses Groq to write a short, creative Instagram/TikTok-style caption for
       the assembled outfit.

Every tool is written to be robust: bad input or an API failure produces a
helpful string / empty list rather than an exception.
"""

from groq import Groq

from config import GROQ_API_KEY, LLM_MODEL, FIT_CARD_TEMPERATURE, OUTFIT_TEMPERATURE
from utils.data_loader import load_listings

# A single shared Groq client. Created once at import time. If the API key is
# missing we leave the client as None and the LLM tools degrade gracefully.
_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None


# ──────────────────────────────────────────────────────────────────────────
# Tool 1 — search_listings  (deterministic, no LLM)
# ──────────────────────────────────────────────────────────────────────────

def search_listings(description: str, size: str = None, max_price: float = None) -> list:
    """
    Search the mock listings catalog and return every item that matches.

    Args:
        description: Free-text query, e.g. "vintage denim jacket". Each word is
                     matched (case-insensitive) against the item's title,
                     description, category, style_tags and brand. An empty or
                     None description matches everything (so size/price filters
                     can still be used on their own).
        size:        Optional size to require, e.g. "M" or "9". An item matches
                     only if this size appears in its ``sizes`` list. "OS"
                     (one-size) items are treated as always available.
        max_price:   Optional price ceiling. Only items priced at or below this
                     value are returned.

    Returns:
        A list of matching listing dicts (the same shape as data/listings.json).
        Returns an empty list ``[]`` when nothing matches. Never raises.
    """
    try:
        listings = load_listings()
    except Exception as exc:  # corrupt/missing data file — fail soft
        print(f"  [search_listings] could not load listings: {exc}")
        return []

    # Build the list of search terms from the free-text description.
    terms = [t for t in (description or "").lower().split() if t]

    # Normalize the requested size for comparison.
    wanted_size = size.strip().lower() if isinstance(size, str) and size.strip() else None

    results = []
    for item in listings:
        try:
            # 1. Text match — combine the useful fields into one searchable blob.
            haystack = " ".join([
                str(item.get("title", "")),
                str(item.get("description", "")),
                str(item.get("category", "")),
                " ".join(item.get("style_tags", [])),
                str(item.get("brand", "")),
            ]).lower()

            # An item passes the text filter if EVERY search term appears in the
            # blob. No terms (empty description) => passes automatically.
            if terms and not all(term in haystack for term in terms):
                continue

            # 2. Size filter.
            if wanted_size is not None:
                item_sizes = [str(s).lower() for s in item.get("sizes", [])]
                if wanted_size not in item_sizes and "os" not in item_sizes:
                    continue

            # 3. Price filter.
            if max_price is not None:
                try:
                    if float(item.get("price", 0)) > float(max_price):
                        continue
                except (TypeError, ValueError):
                    # Item has an unparseable price — skip it rather than crash.
                    continue

            results.append(item)
        except Exception as exc:
            # A single malformed listing should never break the whole search.
            print(f"  [search_listings] skipping malformed item: {exc}")
            continue

    return results


# ──────────────────────────────────────────────────────────────────────────
# Tool 2 — suggest_outfit  (Groq LLM)
# ──────────────────────────────────────────────────────────────────────────

def _format_item(item: dict) -> str:
    """Render a listing dict into a compact human-readable line for the prompt."""
    if not isinstance(item, dict):
        return str(item)
    parts = [item.get("title") or item.get("name") or "Unknown item"]
    if item.get("brand"):
        parts.append(f"by {item['brand']}")
    if item.get("color"):
        parts.append(f"({item['color']})")
    if item.get("category"):
        parts.append(f"[{item['category']}]")
    return " ".join(parts)


def _format_wardrobe(wardrobe: list) -> str:
    """Render a wardrobe (list of item dicts) into a bulleted string."""
    lines = []
    for w in wardrobe:
        if isinstance(w, dict):
            name = w.get("name") or w.get("title") or "item"
            color = w.get("color", "")
            cat = w.get("category", "")
            desc = ", ".join(x for x in [color, cat] if x)
            lines.append(f"- {name}" + (f" ({desc})" if desc else ""))
        else:
            lines.append(f"- {w}")
    return "\n".join(lines)


def suggest_outfit(new_item: dict, wardrobe: list) -> str:
    """
    Recommend how to style ``new_item`` using the user's existing ``wardrobe``.

    Uses Groq's llama-3.3-70b-versatile model. If the wardrobe is empty, the
    model instead gives general styling advice for the new item on its own,
    rather than pretending the user owns things they don't.

    Args:
        new_item: The listing dict the user is considering buying.
        wardrobe: A list of wardrobe item dicts the user already owns. May be
                  empty.

    Returns:
        A styling-advice string. On any API/setup failure, returns a friendly
        fallback string instead of raising.
    """
    if not _client:
        return ("⚠️ Outfit suggestions are unavailable because no GROQ_API_KEY is "
                "configured. Add your key to .env to enable AI styling.")

    new_item_str = _format_item(new_item)
    wardrobe = wardrobe or []

    if wardrobe:
        wardrobe_str = _format_wardrobe(wardrobe)
        user_prompt = (
            f"I'm thinking of buying this new item:\n{new_item_str}\n\n"
            f"Here's what's already in my wardrobe:\n{wardrobe_str}\n\n"
            "Put together ONE complete, wearable outfit that pairs the new item "
            "with pieces from my wardrobe. List the specific pieces, then add a "
            "sentence on the vibe and an occasion to wear it. Keep it under 120 words."
        )
    else:
        # Empty-wardrobe path: don't invent items the user doesn't own.
        user_prompt = (
            f"I'm thinking of buying this new item:\n{new_item_str}\n\n"
            "My wardrobe is currently empty, so give me general styling advice "
            "for this piece: what kinds of items to pair it with, colors that "
            "work, and an occasion to wear it. Keep it under 120 words."
        )

    try:
        response = _client.chat.completions.create(
            model=LLM_MODEL,
            temperature=OUTFIT_TEMPERATURE,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are FitFindr's personal stylist. You give concise, "
                        "practical, encouraging outfit advice. Never recommend "
                        "buying additional items."
                    ),
                },
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        print(f"  [suggest_outfit] Groq call failed: {exc}")
        return ("⚠️ I couldn't generate an outfit suggestion right now "
                f"({type(exc).__name__}). Please try again in a moment.")


# ──────────────────────────────────────────────────────────────────────────
# Tool 3 — create_fit_card  (Groq LLM)
# ──────────────────────────────────────────────────────────────────────────

def create_fit_card(outfit: str, new_item: dict) -> str:
    """
    Write a short, punchy Instagram/TikTok-style caption for the outfit.

    Uses Groq with a higher temperature so repeated calls produce different
    captions (great for a demo — generate, regenerate, get something new).

    Args:
        outfit:   The outfit-suggestion text produced by suggest_outfit().
        new_item: The listing dict the outfit is built around (used for flavor).

    Returns:
        A caption string (1-3 short lines + a few hashtags). If ``outfit`` is
        empty or missing, returns a helpful error string instead of calling the
        model. Never raises.
    """
    # Guard: no outfit means there's nothing to caption.
    if not outfit or not str(outfit).strip():
        return ("⚠️ Can't create a fit card without an outfit. "
                "Generate an outfit suggestion first, then try again.")

    if not _client:
        return ("⚠️ Fit cards are unavailable because no GROQ_API_KEY is "
                "configured. Add your key to .env to enable AI captions.")

    item_str = _format_item(new_item)
    user_prompt = (
        f"Here's the outfit:\n{outfit}\n\n"
        f"The hero piece is: {item_str}\n\n"
        "Write a fun, scroll-stopping social media caption for this fit. "
        "Keep it to 1-3 short lines, use a couple of tasteful emojis, and finish "
        "with 3-5 relevant hashtags. Make it feel fresh and a little playful."
    )

    try:
        response = _client.chat.completions.create(
            model=LLM_MODEL,
            temperature=FIT_CARD_TEMPERATURE,  # high temp => varied captions
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a trendy social-media copywriter who writes "
                        "catchy fashion captions for Instagram and TikTok."
                    ),
                },
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        print(f"  [create_fit_card] Groq call failed: {exc}")
        return ("⚠️ I couldn't write a fit card right now "
                f"({type(exc).__name__}). Please try again in a moment.")
