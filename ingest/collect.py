"""Save new English Bluesky posts about AI, from the last run up to now.

Usage: python ingest/collect.py   (stops by itself once it reaches live)
Requires: pip install -r requirements.txt

Each run writes one file in data/raw/, which Git ignores. Set the RAW_DIR
environment variable to write somewhere else.
"""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from filters import URL, is_about_ai, is_english, is_new_post

DEFAULT_RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW_DIR = Path(os.environ.get("RAW_DIR") or DEFAULT_RAW_DIR)
CURSOR_FILE = RAW_DIR / "cursor.txt"

SECOND = 1_000_000  # Jetstream times are in microseconds

# Restart a little before the last message, so that nothing is missed. This
# creates duplicates between files: remove them later with did + rkey.
OVERLAP = 5 * SECOND

# With no cursor, the stream would start live and the script would stop at once.
FIRST_RUN_LOOKBACK = 5 * 60 * SECOND

# Bluesky only keeps about 37 hours of stream. With an older cursor, it gives no
# error: it silently starts later. Beyond this delay, we report missing data.
MAX_GAP = 60 * SECOND


def load_cursor(start):
    """Return the time_us to resume from."""
    if CURSOR_FILE.exists():
        return int(CURSOR_FILE.read_text()) - OVERLAP
    return start - FIRST_RUN_LOOKBACK


def main():
    start = time.time_ns() // 1000
    cursor = load_cursor(start)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    started_at = datetime.fromtimestamp(start / SECOND, timezone.utc)
    path = RAW_DIR / f"{started_at:%Y-%m-%dT%H-%M-%SZ}.jsonl"

    read = 0  # new posts, before the language and topic filters
    kept = 0
    last_time_us = None  # last message read, whether it was kept or not

    try:
        with (
            # The server keeps sending while we close: do not wait 10 s for it.
            connect(f"{URL}&cursor={cursor}", close_timeout=1) as ws,
            open(path, "x", encoding="utf-8") as file,
        ):
            print(f"Catching up on {(start - cursor) / SECOND:.0f} seconds...")
            while True:
                message = json.loads(ws.recv())
                if last_time_us is None:  # first message
                    gap = message["time_us"] - cursor
                    if gap > MAX_GAP:
                        print(f"WARNING: gap of {gap / SECOND / 3600:.1f} hours")
                last_time_us = message["time_us"]

                if is_new_post(message):
                    read += 1
                    record = message["commit"]["record"]
                    text = record.get("text", "")
                    if is_english(record) and is_about_ai(text):
                        kept += 1
                        post = {
                            "did": message["did"],
                            "rkey": message["commit"]["rkey"],
                            "time_us": last_time_us,
                            "text": text,
                        }
                        file.write(json.dumps(post, ensure_ascii=False) + "\n")

                if last_time_us > start:
                    print("Caught up with live.")
                    break
    except KeyboardInterrupt:
        print("Interrupted: the next run will resume from here.")
    except ConnectionClosed as error:
        print(f"Connection lost: {error}. The next run will resume from here.")

    # Saved only once the posts are safely in the file. After an unexpected
    # crash the cursor does not move, so the next run reads the same period again.
    if last_time_us is not None:
        CURSOR_FILE.write_text(str(last_time_us))
        print(f"{read} posts read, {kept} kept in {path.name}.")


if __name__ == "__main__":
    main()
