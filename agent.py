"""
FitFindr planning loop.

Unlike an LLM-driven agent that "decides" which tool to call, FitFindr uses a
deterministic planning loop. The order is fixed and the branches are explicit:

    search_listings  ->  (if empty) STOP with an error
                     ->  (else) suggest_outfit  ->  create_fit_card

All intermediate results are written into a single ``session`` dict so state is
passed forward explicitly from one tool to the next.
"""

import sys

from utils.data_loader import load_example_wardrobe
from tools import search_listings, suggest_outfit, create_fit_card

# On Windows the default console encoding (cp1252) can't print emoji, which the
# LLM happily includes in captions. Switch stdout/stderr to UTF-8 so debug
# prints never crash the demo. Guarded for older Pythons / odd streams.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def _new_session() -> dict:
    """Return a fresh, empty session state object."""
    return {
        "selected_item": None,
        "outfit_suggestion": None,
        "fit_card": None,
        "error": None,
    }


def _pick_best_item(results: list, max_price: float = None) -> dict:
    """
    Choose the single best listing from the search results.

    Heuristic: prefer the cheapest item that still matched the query — it's the
    most accessible recommendation. Falls back to the first result if prices are
    missing. (Kept simple and deterministic on purpose.)
    """
    try:
        return min(results, key=lambda it: float(it.get("price", float("inf"))))
    except (TypeError, ValueError):
        return results[0]


def run_agent(query: str, size: str = None, max_price: float = None,
              wardrobe: list = None) -> dict:
    """
    Run the full FitFindr planning loop for one user request.

    Args:
        query:     Free-text description of what the user wants to find.
        size:      Optional size filter passed through to search_listings.
        max_price: Optional price ceiling passed through to search_listings.
        wardrobe:  The user's existing wardrobe (list of item dicts). If None,
                   the bundled example wardrobe is used.

    Returns:
        The final ``session`` dict with keys: selected_item, outfit_suggestion,
        fit_card, error.
    """
    session = _new_session()

    if wardrobe is None:
        wardrobe = load_example_wardrobe()

    # ── Step 1: search the catalog ──────────────────────────────────────────
    print(f"\n[agent] Step 1 — search_listings(query={query!r}, size={size!r}, "
          f"max_price={max_price!r})")
    results = search_listings(query, size=size, max_price=max_price)
    print(f"[agent]   -> {len(results)} matching listing(s)")

    # ── Step 2: branch on the search result ─────────────────────────────────
    if not results:
        session["error"] = (
            f"No listings matched '{query}'"
            + (f" in size {size}" if size else "")
            + (f" under ${max_price:g}" if max_price is not None else "")
            + ". Try a broader description, a different size, or a higher budget."
        )
        print(f"[agent]   !! {session['error']}")
        print("[agent]   Stopping early — not calling suggest_outfit / create_fit_card.")
        return session  # <-- hard stop; downstream tools are NOT called

    # ── Step 3: select the best item and save it to session state ───────────
    session["selected_item"] = _pick_best_item(results, max_price=max_price)
    print(f"[agent] Step 3 — selected_item = {session['selected_item'].get('title')}")

    # ── Step 4: suggest an outfit using the selected item + wardrobe ────────
    print(f"[agent] Step 4 — suggest_outfit (wardrobe has {len(wardrobe)} item(s))")
    session["outfit_suggestion"] = suggest_outfit(session["selected_item"], wardrobe)
    print(f"[agent]   -> outfit_suggestion saved ({len(session['outfit_suggestion'])} chars)")

    # ── Step 5: create a fit card from the outfit suggestion ────────────────
    print("[agent] Step 5 — create_fit_card")
    session["fit_card"] = create_fit_card(
        session["outfit_suggestion"], session["selected_item"]
    )
    print(f"[agent]   -> fit_card saved ({len(session['fit_card'])} chars)")

    # ── Step 6: return the completed session ────────────────────────────────
    print("[agent] Step 6 — returning completed session.\n")
    return session


# ──────────────────────────────────────────────────────────────────────────
# Manual demo — run `python agent.py` to exercise both the success and the
# failure paths from the command line.
# ──────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 70)
    print("DEMO 1 — SUCCESS PATH")
    print("=" * 70)
    s1 = run_agent("vintage denim jacket", size="M", max_price=100)
    print("selected_item :", (s1["selected_item"] or {}).get("title"))
    print("\noutfit_suggestion:\n", s1["outfit_suggestion"])
    print("\nfit_card:\n", s1["fit_card"])
    print("error :", s1["error"])

    print("\n" + "=" * 70)
    print("DEMO 2 — FAILURE PATH (impossible search)")
    print("=" * 70)
    s2 = run_agent("designer ballgown", size="XXS", max_price=5)
    print("selected_item :", s2["selected_item"])
    print("outfit_suggestion:", s2["outfit_suggestion"])
    print("fit_card :", s2["fit_card"])
    print("error :", s2["error"])
