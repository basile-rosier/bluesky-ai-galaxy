"""Write the public file read by the page: no text, no author id, no post id.

Usage: python topics/export.py   (after topics/cluster.py)

Topics are named by hand in topics/names.csv. Topic numbers change every time
cluster.py runs on new data, so the script stops if the names are out of date.
"""

import base64
import csv
import json
import sys
from datetime import timedelta, timezone

import duckdb
import numpy as np

from embed import DATABASE, ROOT, WORK_DIR

NAMES_FILE = ROOT / "topics" / "names.csv"
OUTPUT_FILE = ROOT / "site" / "data.json"

# The page gives one colour to each family, in this order.
FAMILIES = [
    "Création",
    "Entreprises et modèles",
    "Société",
    "Risques",
    "Opinions",
    "Usages et actu",
]

NO_TOPIC_CODE = 255  # in data.json, where a topic is stored on one byte

# An exact time could be used to find the original post on Bluesky.
SLOT = timedelta(minutes=10)
HOUR = timedelta(hours=1)

# The page expects positions within these limits.
MAP_LIMIT = 1.15
SPACE_LIMIT = 1.6


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def load_names():
    """Return the named topics, after checking they match the current ones."""
    names = {row["topic_id"]: row for row in read_csv(NAMES_FILE)}
    keywords = {
        row["topic_id"]: row["keywords"] for row in read_csv(WORK_DIR / "topics.csv")
    }
    outdated = [
        topic_id
        for topic_id in sorted(names.keys() | keywords.keys(), key=int)
        if topic_id not in names
        or names[topic_id]["keywords"] != keywords.get(topic_id)
    ]
    if outdated:
        sys.exit(
            f"names.csv does not match topics.csv for topics {', '.join(outdated)}.\n"
            "The topics have changed: read some posts and name them again."
        )
    for row in names.values():
        if row["family"] not in FAMILIES:
            sys.exit(f"Topic {row['topic_id']}: unknown family \"{row['family']}\".")
        if row["hidden"] not in ("yes", "no"):
            sys.exit(f"Topic {row['topic_id']}: hidden must be yes or no.")
    return names


def load_points():
    """Return one row per point, as a dictionary of columns."""
    points_file = WORK_DIR / "points.csv"
    with duckdb.connect(str(DATABASE), read_only=True) as connection:
        points = connection.execute(
            """
            select x, y, z, x2, y2, topic_id, author_id, posted_at
            from read_csv(?) join int_posts_flagged using (post_id)
            """,
            [str(points_file)],
        ).fetchnumpy()
    expected = len(read_csv(points_file))
    if len(points["x"]) != expected:
        sys.exit(f"{expected} points, but only {len(points['x'])} are in the database.")
    return points


def scale_map(positions):
    """Centre the 2D map, ignoring the few most distant points."""
    low, high = np.percentile(positions, [0.2, 99.8], axis=0)
    scaled = (positions - (low + high) / 2) / ((high - low).max() / 2)
    return np.clip(scaled, -MAP_LIMIT, MAP_LIMIT)


def scale_space(positions):
    """Centre the 3D cloud and pull the most distant points closer."""
    centred = positions - np.median(positions, axis=0)
    distance = np.linalg.norm(centred, axis=1, keepdims=True)
    centred = centred / np.percentile(distance, 97) * 0.95
    distance = np.linalg.norm(centred, axis=1, keepdims=True)
    return centred * np.minimum(1.35, distance**0.72) / np.maximum(distance, 1e-6)


def densest_point(positions, radius):
    """Return the position with the most neighbours, where the label goes."""
    distances = ((positions[:, None] - positions[None]) ** 2).sum(-1)
    best = positions[np.argmax((distances < radius**2).sum(1))]
    return [round(float(value), 4) for value in best]


def count_authors(authors, hours, nb_hours):
    """Return the number of distinct authors in each hour."""
    pairs = {(hour, author) for hour, author in zip(hours, authors)}
    return np.bincount([hour for hour, _ in pairs], minlength=nb_hours)


def encode(values, dtype):
    """Pack numbers as base64, much shorter than writing them out in JSON."""
    return base64.b64encode(np.asarray(values).astype(dtype).tobytes()).decode()


def encode_positions(positions, limit):
    return encode((positions / limit + 1) / 2 * 65535, "<u2")


def main():
    names = load_names()
    points = load_points()

    hidden = [int(row["topic_id"]) for row in names.values() if row["hidden"] == "yes"]
    shown = np.flatnonzero(~np.isin(points["topic_id"], hidden))

    # Points are sorted by post_id, so by author: without this, one could see
    # which points come from the same person. Never use a fixed seed here: this
    # code is public, so anyone could run the same shuffle and undo it.
    np.random.default_rng().shuffle(shown)
    points = {name: values[shown] for name, values in points.items()}

    topic_ids, authors = points["topic_id"], points["author_id"]
    posted_at = points["posted_at"].astype("datetime64[us]")
    start = posted_at.min().astype("datetime64[h]")
    slots = (posted_at - start) // np.timedelta64(SLOT)
    hours = (posted_at - start) // np.timedelta64(HOUR)
    nb_hours = int(hours.max()) + 1

    flat = scale_map(np.column_stack([points["x2"], points["y2"]]))
    space = scale_space(np.column_stack([points["x"], points["y"], points["z"]]))
    authors_per_hour = count_authors(authors, hours, nb_hours)

    topics = []
    codes = np.full(len(shown), NO_TOPIC_CODE)
    for row in names.values():
        if row["hidden"] == "yes":
            continue
        inside = topic_ids == int(row["topic_id"])
        codes[inside] = len(topics)
        share = count_authors(authors[inside], hours[inside], nb_hours)
        share = share / np.maximum(authors_per_hour, 1)
        topics.append(
            {
                "name": row["name"],
                "family": FAMILIES.index(row["family"]),
                "posts": int(inside.sum()),
                "authors": len(np.unique(authors[inside])),
                "author_share": [round(float(value), 4) for value in share],
                "label_2d": densest_point(flat[inside], 0.05),
                "label_3d": densest_point(space[inside], 0.07),
            }
        )

    data = {
        "start": start.astype("datetime64[s]").item().replace(tzinfo=timezone.utc).isoformat(),
        "hours": nb_hours,
        "slot_minutes": int(SLOT.total_seconds() // 60),
        "posts": len(shown),
        "authors": len(np.unique(authors)),
        "families": FAMILIES,
        "topics": topics,
        "authors_per_hour": authors_per_hour.tolist(),
        # One value per point, all in the same order.
        "map_limit": MAP_LIMIT,
        "space_limit": SPACE_LIMIT,
        "xy": encode_positions(flat, MAP_LIMIT),
        "xyz": encode_positions(space, SPACE_LIMIT),
        "slot": encode(slots, "<u2"),
        "topic": encode(codes, "u1"),
    }
    OUTPUT_FILE.parent.mkdir(exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    OUTPUT_FILE.write_text(text, encoding="utf-8")
    print(
        f"{len(shown)} points, {len(topics)} topics, {len(hidden)} hidden, "
        f"{OUTPUT_FILE.stat().st_size // 1024} KB in {OUTPUT_FILE.relative_to(ROOT)}."
    )


if __name__ == "__main__":
    main()
