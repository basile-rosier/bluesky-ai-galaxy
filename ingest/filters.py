"""Jetstream address and post filters, shared by stream.py and collect.py."""

import re

URL = (
    "wss://jetstream2.us-east.bsky.network/subscribe"
    "?wantedCollections=app.bsky.feed.post"
)

# \b marks a word boundary, so "AI" does not match inside "SAID" or "PAID".
# "AI" is case-sensitive as a trade-off: in English posts, lowercase "ai" usually
# does mean AI, so we lose about 5% of relevant posts to keep the rule simple.
# Product names catch posts that never say "AI". "Claude" is also a first name,
# so expect some noise. "Gemini" alone is left out because of the zodiac sign.
# The (?i:...) group ignores case for the unambiguous terms.
AI_PATTERN = re.compile(
    r"\b(?:AI|AIs|A\.I|AGI|LLMs?|GPT|Claude|Copilot|Grok|DeepSeek|Midjourney"
    r"|(?i:artificial intelligence|machine learning|deep learning"
    r"|neural networks?|language models?|generative ai"
    r"|chatgpt|openai|anthropic|genai|google gemini))\b"
)


def is_new_post(message):
    """Reject deletions, edits and account events (which have no "commit")."""
    return message.get("commit", {}).get("operation") == "create"


def is_english(record):
    # "langs" is sometimes missing. We drop those posts: we cannot tell their
    # language without a detector, and losing some English posts is better than
    # mixing other languages into the data.
    # "en-US" and "en-GB" count as English, and so do multilingual posts.
    langs = record.get("langs") or []
    return any(lang.split("-")[0].lower() == "en" for lang in langs)


def is_about_ai(text):
    return AI_PATTERN.search(text) is not None
