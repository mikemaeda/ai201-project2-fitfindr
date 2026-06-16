# 👗 FitFindr — AI Engineering Project 2

FitFindr is a personal shopping + styling assistant. You describe a piece of
clothing you want (plus an optional size and budget), and FitFindr:

1. **finds** a matching listing in its catalog,
2. **styles** it into a full outfit using clothes you already own, and
3. **writes** a ready-to-post Instagram/TikTok "fit card" caption for the look.

It's built on a **deterministic planning loop** (not an "LLM decides what to do"
agent): the tool order is fixed in code, and the workflow short-circuits with a
clear error if no listing matches.

---

## Setup

**1. Create and activate a virtual environment:**

```bash
python -m venv .venv
source .venv/bin/activate      # Mac/Linux
# or: .venv\Scripts\activate   # Windows
```

**2. Install dependencies:**

```bash
pip install -r requirements.txt
```

**3. Add your Groq API key.** Copy `.env.example` to `.env` and paste in your key
from [console.groq.com](https://console.groq.com):

```
GROQ_API_KEY=your_groq_api_key_here
```

**4. Run it:**

```bash
python app.py        # launches the Gradio web app
python agent.py      # runs a command-line demo (success + failure paths)
pytest tests/        # runs the test suite
```

---

## Project Structure

```
ai201-project2-fitfindr-starter/
├── app.py                    ← Gradio UI + handle_query()
├── agent.py                  ← run_agent() deterministic planning loop
├── tools.py                  ← the three tools
├── config.py                 ← API key, model, temperatures, data path
├── planning.md               ← design document (specs + diagram)
├── data/
│   ├── listings.json         ← 15-item mock clothing catalog
│   └── wardrobe_schema.json  ← wardrobe item schema + example wardrobe
├── utils/
│   └── data_loader.py        ← load_listings() / load_example_wardrobe()
├── tests/
│   └── test_tools.py         ← pytest suite (8 tests)
└── requirements.txt
```

---

## Tool Inventory

| Tool | Function Signature | Inputs | Outputs | Purpose | Failure Handling |
|------|--------------------|--------|---------|---------|------------------|
| **search_listings** | `search_listings(description, size=None, max_price=None)` | `description: str`, `size: str`, `max_price: float` | `list[dict]` of matching listings, or `[]` | Deterministic local catalog search (no LLM) | `try/except`; returns `[]` on load failure, skips malformed items, never raises |
| **suggest_outfit** | `suggest_outfit(new_item, wardrobe)` | `new_item: dict`, `wardrobe: list[dict]` | `str` styling advice | Style the found item with the user's existing clothes (Groq `llama-3.3-70b-versatile`) | Empty wardrobe → general styling advice; API/key failure → friendly fallback string |
| **create_fit_card** | `create_fit_card(outfit, new_item)` | `outfit: str`, `new_item: dict` | `str` caption | Creative social-media caption for the outfit (Groq, `temperature=0.9` for variety) | Empty outfit → helpful error string (no API call); API failure → friendly fallback string |

---

## Planning Loop

The loop is **deterministic** — the order is fixed and the branch is explicit in
code. It is **not** "the AI decides which tool to use."

1. Call `search_listings(query, size, max_price)`.
2. **If `search_listings` returns `[]`:** store a helpful message in
   `session["error"]` and **stop immediately**. `suggest_outfit` and
   `create_fit_card` are **not** called.
3. **Otherwise:** pick the best match (the cheapest matching item) and save it to
   `session["selected_item"]`.
4. Call `suggest_outfit(selected_item, wardrobe)` → save to
   `session["outfit_suggestion"]`.
5. Call `create_fit_card(outfit_suggestion, selected_item)` → save to
   `session["fit_card"]`.
6. Return the completed `session`.

Each step feeds the next: `suggest_outfit` always receives the exact item chosen
in step 3, and `create_fit_card` always receives the exact outfit text from
step 4.

---

## State Management

All state lives in a single `session` dict that flows through the loop:

| Key | Set by | Meaning |
|-----|--------|---------|
| `selected_item` | step 3 | The listing dict the workflow chose. `None` if search failed. |
| `outfit_suggestion` | step 4 | The styling text from `suggest_outfit`. `None` if the loop stopped early. |
| `fit_card` | step 5 | The caption from `create_fit_card`. `None` if the loop stopped early. |
| `error` | step 2 | A human-readable "no match" message. `None` on the success path. |

**Data flow:** `search_listings` → `selected_item` → (fed into) `suggest_outfit`
→ `outfit_suggestion` → (fed into) `create_fit_card` → `fit_card`. `app.py`'s
`handle_query()` reads these keys and maps them onto the **Best Match**,
**Outfit Idea**, **Fit Card**, and **Status** panels.

---

## Error Handling (with examples)

- **Search failure (no match):** Query `designer ballgown`, size `XXS`, budget
  `$5`. Nothing in the catalog matches, so `search_listings` returns `[]`, the
  loop sets `session["error"]` to *"No listings matched 'designer ballgown' in
  size XXS under $5…"* and stops. The UI shows the error and no outfit/fit card —
  the LLM tools are never called.
- **Empty wardrobe:** If the user's wardrobe list is empty, `suggest_outfit`
  doesn't crash or invent clothes — it switches to general styling advice for
  the new item on its own.
- **Empty outfit string:** If `create_fit_card` is called with an empty `outfit`,
  it returns a helpful error string (*"Can't create a fit card without an
  outfit…"*) **without** making an API call.
- **API / key issues:** Both LLM tools catch exceptions and return a friendly
  fallback string, so one failing call never breaks the whole run.

---

## Spec Reflection

- **One way planning helped:** Writing the tool specs and the architecture
  diagram in `planning.md` first made the early-stop branch obvious. Because I'd
  already drawn the "results == [] → return" arrow, I implemented the loop so the
  LLM tools genuinely aren't called on a failed search — instead of calling them
  and getting empty/garbage output.
- **One thing implementation changed and why:** My original plan was for
  `search_listings` to do simple substring matching on the description as a whole
  string. While implementing I switched to **per-word AND matching** (split the
  query into words, require all of them) because whole-string matching failed on
  natural queries like *"vintage denim jacket"* where the words don't appear in
  that exact order in the data. I also added a `_pick_best_item` step (cheapest
  match) that wasn't in the first draft, so the UI always has one clear pick.

---

## AI Usage

I used **Claude Code** as a pair programmer, driven by my `planning.md` specs:

- **Example 1 — `search_listings` from the spec.** I gave Claude Code the Tool 1
  specification (signature, the three filters, the `[]`-on-no-match contract) and
  asked it to implement the function. I then **manually reviewed** the filter
  logic and **changed** it from substring matching to per-word AND matching so
  multi-word queries worked against the catalog, and I confirmed by hand that the
  size/price filters excluded the right items.
- **Example 2 — the planning loop from the architecture diagram.** I used the
  diagram to have Claude Code build `run_agent()`. I **reviewed** it to make sure
  the failure branch returns *before* the LLM tools (so they're truly skipped),
  and I **added** debug `print` statements at each step so I can show state being
  passed forward (`selected_item` → `outfit_suggestion` → `fit_card`) in my demo
  video.

In both cases I treated the generated code as a draft: I read it, checked it
against the data and the spec, ran `pytest tests/`, and fixed anything that
didn't match before keeping it.
