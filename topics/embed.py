"""Turn each post into a vector: posts about the same subject get close vectors.

Usage: python topics/embed.py                (all posts)
       python topics/embed.py --limit 1000   (quick test, in a separate file)
Requires: pip install -r requirements-topics.txt -r requirements-dbt.txt
          and an up-to-date "dbt build".

Writes data/work/embeddings.npz, which Git ignores.
"""

import argparse
import re
import time
from pathlib import Path

import duckdb
import numpy as np
from fastembed import TextEmbedding

ROOT = Path(__file__).resolve().parent.parent
DATABASE = ROOT / "transform" / "bluesky.duckdb"
WORK_DIR = ROOT / "data" / "work"

MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# Without this, posts could be grouped by website rather than by subject.
# Keep it identical to the pattern in int_posts_flagged.sql.
LINK_PATTERN = re.compile(
    r"https?://\S+|\bwww\.\S+|\b([a-z0-9-]+\.)+[a-z]{2,}/\S*", re.IGNORECASE
)

# Same problem with mentions: posts would be grouped by how many they contain.
# A Bluesky handle always has a dot (@name.bsky.social), so "@OpenAI" is kept.
MENTION_PATTERN = re.compile(r"(?<!\w)@[\w-]+(?:\.[\w-]+)+")


def load_posts(limit):
    """Return (post_id, post_text) rows, sorted by post_id."""
    query = """
        select post_id, post_text
        from int_posts_flagged
        where not is_repeat and not is_empty
    """
    if limit:
        # Sorting by hash gives a mix of authors, and the same one every time.
        query += f" order by hash(post_id) limit {limit}"
    with duckdb.connect(str(DATABASE), read_only=True) as connection:
        return connection.sql(f"from ({query}) order by post_id").fetchall()


def clean(text):
    text = LINK_PATTERN.sub(" ", text)
    text = MENTION_PATTERN.sub(" ", text)
    return " ".join(text.split())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="only embed this many posts")
    limit = parser.parse_args().limit

    posts = [(post_id, clean(text)) for post_id, text in load_posts(limit)]
    # A post made only of mentions and links has no subject.
    posts = [(post_id, text) for post_id, text in posts if text]
    post_ids = np.array([post_id for post_id, _ in posts])
    texts = [text for _, text in posts]
    print(f"{len(texts)} posts to embed...")

    start = time.time()
    # embed() returns the vectors in the same order as the texts.
    vectors = np.array(list(TextEmbedding(MODEL).embed(texts)), dtype=np.float32)
    print(f"Done in {time.time() - start:.0f} seconds.")

    # One missing row would silently give every following post a wrong subject.
    if len(vectors) != len(post_ids):
        raise RuntimeError(f"{len(post_ids)} posts but {len(vectors)} vectors")

    # Ids and vectors share one file, so they cannot come from different runs.
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    path = WORK_DIR / ("embeddings_sample.npz" if limit else "embeddings.npz")
    np.savez(path, post_ids=post_ids, vectors=vectors)
    print(f"{vectors.shape[0]} vectors of {vectors.shape[1]} values in {path.name}.")


if __name__ == "__main__":
    main()
