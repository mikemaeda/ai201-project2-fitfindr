import os
from dotenv import load_dotenv

load_dotenv()

# --- LLM ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
LLM_MODEL = "llama-3.3-70b-versatile"

# Temperature used by the creative caption generator. Higher = more varied
# captions across repeated generations (see create_fit_card in tools.py).
FIT_CARD_TEMPERATURE = 0.9

# Slightly lower temperature for outfit suggestions — we still want some
# variety, but the advice should stay grounded and practical.
OUTFIT_TEMPERATURE = 0.6

# --- Data ---
DATA_PATH = "./data"
