"""
FitFindr — Gradio front end.

The UI collects a search query plus optional size / budget filters, runs the
deterministic planning loop in agent.run_agent(), and maps the resulting
session state onto four output panels:

    selected_item     -> "Best Match" panel
    outfit_suggestion -> "Outfit Idea" panel
    fit_card          -> "Fit Card" panel
    error             -> "Status" panel (shown when something goes wrong)
"""

import gradio as gr

from agent import run_agent
from utils.data_loader import load_example_wardrobe

# The default wardrobe used for styling suggestions in the UI.
_WARDROBE = load_example_wardrobe()
_WARDROBE_MD = "\n".join(
    f"- {w['name']}" + (f" ({w.get('color')})" if w.get("color") else "")
    for w in _WARDROBE
)

EXAMPLE_QUERIES = [
    ["vintage denim jacket", "M", 100],
    ["cozy winter sweater", "S", 60],
    ["going-out summer dress", "S", 150],
    ["streetwear cargo pants", "L", 90],
    ["minimal gold necklace", "OS", 120],
    ["designer ballgown", "XXS", 5],  # intentional miss — shows the error path
]


def _format_item_card(item: dict) -> str:
    """Render the selected listing as friendly markdown."""
    if not item:
        return "_No item selected._"
    tags = ", ".join(item.get("style_tags", []))
    return (
        f"### {item.get('title', 'Item')}\n"
        f"**Brand:** {item.get('brand', '—')}  \n"
        f"**Category:** {item.get('category', '—')}  \n"
        f"**Color:** {item.get('color', '—')}  \n"
        f"**Price:** ${item.get('price', '—')}  \n"
        f"**Available sizes:** {', '.join(str(s) for s in item.get('sizes', []))}  \n"
        f"**Style:** {tags}\n\n"
        f"> {item.get('description', '')}"
    )


def handle_query(query: str, size: str, max_price):
    """
    Gradio callback. Runs the planning loop and maps the session onto the four
    output panels.

    Returns a tuple aligned with the output components:
        (status_markdown, best_match_markdown, outfit_markdown, fit_card_markdown)
    """
    # Normalize inputs coming from the UI widgets.
    query = (query or "").strip()
    size = (size or "").strip() or None
    try:
        max_price = float(max_price) if max_price not in (None, "", 0) else None
    except (TypeError, ValueError):
        max_price = None

    if not query:
        return (
            "⚠️ Please enter what you're looking for.",
            "_No item selected._",
            "",
            "",
        )

    session = run_agent(query, size=size, max_price=max_price, wardrobe=_WARDROBE)

    # Error / empty-result branch.
    if session["error"]:
        return (
            f"❌ {session['error']}",
            "_No item selected._",
            "",
            "",
        )

    # Success branch.
    status = "✅ Found a match and styled a full look for you!"
    best_match = _format_item_card(session["selected_item"])
    outfit = session["outfit_suggestion"] or "_No outfit suggestion._"
    fit_card = session["fit_card"] or "_No fit card._"
    return status, best_match, outfit, fit_card


# ──────────────────────────────────────────────────────────────────────────
# UI
# ──────────────────────────────────────────────────────────────────────────

with gr.Blocks(title="FitFindr") as demo:
    gr.Markdown(
        """
# 👗 FitFindr
*Describe what you want, and I'll find a matching piece, style it with your
wardrobe, and write you a ready-to-post fit card.*
"""
    )

    with gr.Row():
        # ── Sidebar: the user's wardrobe ──
        with gr.Column(scale=1, min_width=240):
            gr.Markdown("### 🧥 My Wardrobe")
            gr.Markdown(_WARDROBE_MD)
            gr.Markdown("---")
            gr.Markdown(
                "**Tip:** try a vibe + a piece, e.g. *streetwear cargo pants* "
                "or *going-out summer dress*. Add a size and budget to narrow it down."
            )

        # ── Main column: inputs + outputs ──
        with gr.Column(scale=3):
            with gr.Row():
                query_in = gr.Textbox(
                    label="What are you looking for?",
                    placeholder="e.g. vintage denim jacket",
                    scale=3,
                )
                size_in = gr.Textbox(label="Size (optional)", placeholder="M, 9, OS…", scale=1)
                price_in = gr.Number(label="Max price (optional)", value=None, scale=1)

            search_btn = gr.Button("✨ Find my fit", variant="primary")

            status_out = gr.Markdown(label="Status")

            with gr.Row():
                with gr.Column():
                    gr.Markdown("### 🛍️ Best Match")
                    best_match_out = gr.Markdown()
                with gr.Column():
                    gr.Markdown("### 🎨 Outfit Idea")
                    outfit_out = gr.Markdown()
                with gr.Column():
                    gr.Markdown("### 📸 Fit Card")
                    fit_card_out = gr.Markdown()

            gr.Examples(
                examples=EXAMPLE_QUERIES,
                inputs=[query_in, size_in, price_in],
                label="Try one of these",
            )

    outputs = [status_out, best_match_out, outfit_out, fit_card_out]
    search_btn.click(handle_query, inputs=[query_in, size_in, price_in], outputs=outputs)
    query_in.submit(handle_query, inputs=[query_in, size_in, price_in], outputs=outputs)


if __name__ == "__main__":
    demo.launch(
        theme=gr.themes.Default(
            primary_hue="pink",
            secondary_hue="purple",
            neutral_hue="slate",
            font=[gr.themes.GoogleFont("Inter"), "sans-serif"],
        )
    )
