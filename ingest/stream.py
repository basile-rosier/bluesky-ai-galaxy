"""Print new English Bluesky posts about AI, live from Jetstream.

Usage: python ingest/stream.py   (Ctrl+C to stop)
Requires: pip install -r requirements.txt
"""

import json
import sys
from datetime import datetime

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from filters import URL, is_about_ai, is_english, is_new_post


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
