"""Print new English Bluesky posts about AI, live from Jetstream.

Usage: python ingest/stream.py   (Ctrl+C to stop)
Requires: pip install -r requirements.txt
"""

import json
import re
import sys
from datetime import datetime

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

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


def main():
    # Windows may not use UTF-8 by default, and emojis would crash print().
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    read = 0  # new posts, before the language and topic filters
    kept = 0

    try:
        with connect(URL) as ws:
            print("Connected. Press Ctrl+C to stop.")
            while True:
                message = json.loads(ws.recv())
                if not is_new_post(message):
                    continue
                read += 1

                record = message["commit"]["record"]
                text = record.get("text", "")
                if not is_english(record) or not is_about_ai(text):
                    continue
                kept += 1

                # time_us is in microseconds; shown in local time.
                time = datetime.fromtimestamp(message["time_us"] / 1_000_000)
                print(f"[{time:%H:%M:%S}] {text}\n", flush=True)
    except KeyboardInterrupt:
        pass
    except ConnectionClosed as error:
        print(f"Connection lost: {error}")
    finally:
        print(f"{read} posts read, {kept} kept.")


if __name__ == "__main__":
    main()
