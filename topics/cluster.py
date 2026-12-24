"""Place each post in 3D and group the posts by subject.

Usage: python topics/cluster.py   (after topics/embed.py)
Requires: pip install -r requirements-topics.txt -r requirements-dbt.txt

Writes three files in data/work/, which Git ignores:
- projections.npz: the UMAP results, reused as long as the vectors do not change;
- points.csv: post_id, x, y, z, topic_id, one row per post;
- topics.csv: topic_id, posts, authors, keywords, one row per topic.
"""

import csv
import hashlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import duckdb
import numpy as np
from sklearn.cluster import HDBSCAN
from sklearn.feature_extraction.text import CountVectorizer

from embed import DATABASE, WORK_DIR, clean

# 5 dimensions keep more information, so they are used to form the groups.
# 3 dimensions are only used for display.
CLUSTER_UMAP = {"n_components": 5, "n_neighbors": 15, "min_dist": 0.0}
DISPLAY_UMAP = {"n_components": 3, "n_neighbors": 15, "min_dist": 0.03}

# Smallest group that counts as a topic. 200 gives about 50 topics on 40 hours of
# data, few enough to name by hand. Increase it with 7 days of data.
MIN_CLUSTER_SIZE = 200
MIN_SAMPLES = 10

NO_TOPIC = -1  # HDBSCAN's label for posts that belong to no group

KEYWORDS_PER_TOPIC = 10

# With fewer authors than this share of its posts, a group is probably spam.
# On 40 hours of data, adverts were at 0.28 and 0.34, and most topics above 0.6.
SPAM_AUTHOR_SHARE = 0.4


def project(vectors, settings):
    from umap import UMAP  # slow to import, and only needed without a cache

    return UMAP(metric="cosine", random_state=42, **settings).fit_transform(vectors)


def load_projections(vectors):
    """Return the 5D and 3D positions, computed only if something changed."""
    path = WORK_DIR / "projections.npz"
    fingerprint = hashlib.sha256(vectors.tobytes())
    fingerprint.update(repr((CLUSTER_UMAP, DISPLAY_UMAP)).encode())
    key = fingerprint.hexdigest()

    if path.exists():
        with np.load(path) as saved:
            if str(saved["key"]) == key:
                print("Reusing the saved projections.")
                return saved["cluster"], saved["display"]

    print("Computing the two projections, this takes a few minutes...")
    start = time.time()
    # random_state limits UMAP to one processor core, so run both side by side.
    with ProcessPoolExecutor(max_workers=2) as pool:
        cluster = pool.submit(project, vectors, CLUSTER_UMAP)
        display = pool.submit(project, vectors, DISPLAY_UMAP)
        cluster, display = cluster.result(), display.result()
    np.savez(path, key=key, cluster=cluster, display=display)
    print(f"Done in {time.time() - start:.0f} seconds.")
    return cluster, display


def load_posts(post_ids):
    """Return the author and text of each post, in the order of post_ids."""
    with duckdb.connect(str(DATABASE), read_only=True) as connection:
        rows = connection.sql(
            "select post_id, author_id, post_text from int_posts_flagged"
        ).fetchall()
    posts = {post_id: (author_id, text) for post_id, author_id, text in rows}
    authors = np.array([posts[post_id][0] for post_id in post_ids])
    texts = [clean(posts[post_id][1]) for post_id in post_ids]
    return authors, texts


def find_keywords(texts, topic_ids):
    """Return, for each topic, the words much more frequent in it than overall."""
    # binary=True counts a word once per post. Words start with a letter.
    vectorizer = CountVectorizer(
        binary=True,
        stop_words="english",
        min_df=10,
        token_pattern=r"(?u)\b[^\W\d_]\w+\b",
    )
    counts = vectorizer.fit_transform(texts)
    words = vectorizer.get_feature_names_out()
    overall = np.asarray(counts.mean(axis=0)).ravel()

    keywords = {}
    for topic_id in np.unique(topic_ids[topic_ids != NO_TOPIC]):
        inside = np.asarray(counts[topic_ids == topic_id].mean(axis=0)).ravel()
        # The ratio alone would favour very rare words, so it is weighted by how
        # common the word is inside the topic.
        with np.errstate(divide="ignore", invalid="ignore"):
            score = np.where(inside > 0, inside * np.log(inside / overall), 0)
        best = np.argsort(-score)[:KEYWORDS_PER_TOPIC]
        keywords[topic_id] = " ".join(words[best])
    return keywords


def write_csv(name, header, rows):
    with open(WORK_DIR / name, "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def main():
    # Windows may not use UTF-8 by default, and some keywords would crash print().
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    with np.load(WORK_DIR / "embeddings.npz") as saved:
        post_ids, vectors = saved["post_ids"], saved["vectors"]
    authors, texts = load_posts(post_ids)
    cluster, display = load_projections(vectors)

    topic_ids = HDBSCAN(
        min_cluster_size=MIN_CLUSTER_SIZE,
        min_samples=MIN_SAMPLES,
        cluster_selection_method="leaf",
        n_jobs=-1,
        copy=True,
    ).fit_predict(cluster)

    topics = []
    for topic_id, keywords in find_keywords(texts, topic_ids).items():
        inside = topic_ids == topic_id
        topics.append(
            (topic_id, inside.sum(), len(np.unique(authors[inside])), keywords)
        )
    topics.sort(key=lambda topic: -topic[1])

    points = zip(post_ids, *display.T, topic_ids)
    write_csv("points.csv", ["post_id", "x", "y", "z", "topic_id"], points)
    write_csv("topics.csv", ["topic_id", "posts", "authors", "keywords"], topics)

    no_topic = (topic_ids == NO_TOPIC).mean()
    print(f"{len(topics)} topics, {no_topic:.0%} of {len(post_ids)} posts without one.")
    for topic_id, posts, nb_authors, keywords in topics:
        if nb_authors < SPAM_AUTHOR_SHARE * posts:
            print(
                f"WARNING: topic {topic_id} looks like spam, "
                f"{posts} posts by {nb_authors} authors: {keywords}"
            )


if __name__ == "__main__":
    main()
