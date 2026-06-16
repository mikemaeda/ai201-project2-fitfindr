# FitFindr — Planning & Design Document

## 1. Interaction Explanation

FitFindr is a personal shopping + styling assistant: the user describes a piece
of clothing they want (optionally with a size and a budget), and FitFindr finds
a matching listing, suggests a full outfit using clothes the user already owns,
and writes a social-media "fit card" caption for the look. The deterministic
planning loop always calls `search_listings` first; `suggest_outfit` and
`create_fit_card` are only triggered **after** a match is found, in that order.
If the search returns nothing (e.g. an impossible query), the loop stores a
helpful error message in the session and stops immediately — the two LLM tools
are never called — and if an individual LLM tool fails, it returns a friendly
fallback string instead of crashing so the rest of the workflow still completes.

---

## 2. Tool Specifications

### Tool 1 — `search_listings(description, size, max_price)`

- **Purpose:** Find clothing listings in the local mock catalog that match the
  user's request. This is a deterministic, local search — **no LLM** is used,
  so it's fast, free, and fully testable.
- **Inputs:**
  - `description: str` — free-text query (e.g. `"vintage denim jacket"`). May be
    empty, in which case only the size/price filters apply.
  - `size: str = None` — optional size to require (e.g. `"M"`, `"9"`, `"OS"`).
  - `max_price: float = None` — optional price ceiling.
- **Outputs:** `list[dict]` — every matching listing dictionary (same shape as
  `data/listings.json`). Returns `[]` if nothing matches.
- **How filtering works:**
  1. **Text match** — the description is split into lowercase words. Each
     listing's `title`, `description`, `category`, `style_tags` and `brand` are
     concatenated into one searchable string. A listing passes only if **every**
     search word appears somewhere in that string (AND-matching). An empty
     description matches everything.
  2. **Size match** — if `size` is given, the listing must list that size in its
     `sizes` array (case-insensitive). One-size items (`"OS"`) always pass.
  3. **Price match** — if `max_price` is given, the listing's `price` must be
     `<= max_price`.
- **Failure behavior:** Wrapped in `try/except`. If the data file can't be
  loaded it returns `[]`; a single malformed listing is skipped rather than
  crashing the whole search. The function never raises.

### Tool 2 — `suggest_outfit(new_item, wardrobe)`

- **Purpose:** Recommend how to style the found item using pieces the user
  already owns. Uses Groq `llama-3.3-70b-versatile`.
- **Inputs:**
  - `new_item: dict` — the selected listing dictionary.
  - `wardrobe: list[dict]` — the user's existing wardrobe items.
- **Outputs:** `str` — concise styling advice (one outfit + vibe + occasion).
- **How it uses the wardrobe:** The wardrobe items are formatted into a bulleted
  list and passed to the model, which is instructed to build **one** complete
  outfit pairing the new item with existing pieces, and explicitly told **not**
  to recommend buying more items.
- **Empty wardrobe handling:** If the wardrobe is empty, the prompt switches to a
  "general styling advice" mode — the model suggests colors, pairings, and an
  occasion for the new item on its own, instead of inventing clothes the user
  doesn't own. It returns a useful string either way.
- **Failure behavior:** If no API key is configured, returns a clear "unavailable"
  string. Any API exception is caught and returns a friendly retry message.

### Tool 3 — `create_fit_card(outfit, new_item)`

- **Purpose:** Generate a creative Instagram/TikTok-style caption for the
  assembled outfit. Uses Groq `llama-3.3-70b-versatile`.
- **Inputs:**
  - `outfit: str` — the styling text produced by `suggest_outfit`.
  - `new_item: dict` — the hero piece, used for flavor in the caption.
- **Outputs:** `str` — a short caption (1–3 lines + 3–5 hashtags).
- **How it varies captions:** The model is called with `temperature = 0.9`
  (configurable in `config.py` as `FIT_CARD_TEMPERATURE`). The high temperature
  means regenerating produces meaningfully different captions — great for a demo
  where you click "Find my fit" twice and get fresh copy.
- **Failure handling:** If `outfit` is empty or missing, it returns a helpful
  error string **without** calling the API (there's nothing to caption). If the
  API call fails, it returns a friendly retry message. Never raises.

---

## 3. Planning Loop (actual logic)

```
receive (query, size, max_price, wardrobe)

initialize session = {selected_item: None, outfit_suggestion: None,
                      fit_card: None, error: None}

results = search_listings(query, size, max_price)

if results == []:
    session["error"] = helpful "no match" message
    return session            # STOP — do NOT call suggest_outfit
                              #        do NOT call create_fit_card
else:
    session["selected_item"] = pick_best_item(results)   # cheapest match

session["outfit_suggestion"] = suggest_outfit(selected_item, wardrobe)

session["fit_card"] = create_fit_card(outfit_suggestion, selected_item)

return session
```

The key design decision: **the order and the branch are fixed in code, not
decided by an LLM.** `suggest_outfit` always receives the exact item chosen in
the previous step, and `create_fit_card` always receives the exact outfit text
from the step before it. State flows forward through the `session` dict.

---

## 4. Architecture Diagram

```
                            User
                              |
                       (query, size, max_price, wardrobe)
                              |
                              v
                  ┌───────────────────────┐
                  │     Planning Loop      │   (agent.run_agent)
                  └───────────────────────┘
                              |
                              v
                     search_listings()
                              |
                  ┌───────────┴───────────┐
                  |                       |
            results == []           results found
                  |                       |
                  v                       v
        session["error"] = msg     session["selected_item"]
                  |                       |
                  v                       v
          return session          ┌──────────────┐
        (STOP — LLM tools         │ Session State│
         are NOT called)          └──────────────┘
                                          |
                                          v
                                   suggest_outfit()
                                          |
                                          v
                            session["outfit_suggestion"]
                                          |
                                          v
                                   create_fit_card()
                                          |
                                          v
                               session["fit_card"]
                                          |
                                          v
                                  Final Response
                              (mapped to UI panels)
```

**Error branch:** When `search_listings` returns `[]`, the loop writes a message
into `session["error"]` and returns immediately. `suggest_outfit` and
`create_fit_card` are skipped entirely, so the user gets a clear "no match"
message instead of a broken or empty outfit.

---

## 5. AI Tool Plan

For this project I planned to use **Claude Code** as a pair programmer, but to
keep myself in control of the design:

1. **Spec first, code second.** I wrote this `planning.md` (tool signatures,
   inputs/outputs, the loop branches, and the diagram) *before* generating any
   implementation. That way the AI had a precise target instead of guessing.
2. **Implement from the spec.** I fed the tool specs above into Claude Code and
   asked it to implement each `tools.py` function exactly to signature —
   especially the deterministic AND-matching search and the empty-wardrobe /
   empty-outfit edge cases.
3. **Build the loop from the diagram.** I used the architecture diagram to drive
   the `run_agent` planning loop, making sure the early-stop branch was real
   (the LLM tools genuinely aren't called when search is empty).
4. **Verify manually.** I read every generated function, checked the filter
   logic against the listings data by hand, and confirmed the session-state keys
   matched what `app.py` reads.
5. **Test with pytest.** I wrote `tests/test_tools.py` covering normal search,
   impossible search, price filtering, the empty-wardrobe path, and the
   empty-outfit error path, then ran `pytest tests/` until everything passed.

The goal was to use AI to move fast on boilerplate while I owned the
architecture and the correctness checks.
