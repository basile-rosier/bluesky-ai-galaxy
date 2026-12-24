# bluesky-ai-galaxy

An interactive 3D map of what people say about AI on Bluesky. Each point of light is one post, and posts about similar subjects are close together.

**[Open the map](https://basile-rosier.github.io/bluesky-ai-galaxy/)** (the page is in French)

[![The map: thousands of coloured points grouped by topic, on a dark background](docs/galaxy.jpg)](https://basile-rosier.github.io/bluesky-ai-galaxy/)

The current map is built from **test data**: 56,552 English posts by 29,006 authors, in 49 topics, collected over about 40 hours from 22 to 24 December 2026. A longer collection is planned for January 2027.

## What you can do on the map

- Turn it in 3D, or switch to a flat 2D view.
- Play the timeline and watch topics light up as people post.
- Jump to the key moments, when a topic took up an unusual share of the conversation, or let the guided tour show them.
- Search for a topic, or filter topics by family.

## How it works

| Step | Code | What it does |
| --- | --- | --- |
| Collect | `ingest/` | Reads the public Bluesky stream (Jetstream) and keeps new English posts that mention AI |
| Clean and test | `transform/` | dbt models on DuckDB: removes duplicates, flags repeated posts, checks for gaps in the collection |
| Embed | `topics/embed.py` | Turns each post into a vector with all-MiniLM-L6-v2, on your own machine |
| Group | `topics/cluster.py` | Places the posts with UMAP and finds the topics with HDBSCAN |
| Name and export | `topics/names.csv`, `topics/export.py` | Topics are named by hand, then written to one public file, `site/data.json` |
| Show | `site/index.html` | One HTML file with WebGL2, no library and no build step |

GitHub Actions publishes `site/` on GitHub Pages at each change.

## Privacy

Raw posts contain text and user ids, so they stay in a separate private repository and are never published here. For each post, the public file only has a position, a topic and a time rounded down to 10 minutes. The points are shuffled, so their order does not reveal which ones come from the same person.

## Limits

- Posts are selected by keywords. Some relevant posts are missed, for example those that only write "ai" in lowercase, and some unrelated ones get in, such as people named Claude.
- Only posts marked as English are kept. Repeated posts from the same author are left out, and so are five groups that say little about AI: other languages, job adverts, hashtag lists and one unclear group.
- About 54% of the points belong to no topic. They are shown in grey.
- Distances are only a guide: close points are about similar things, but twice as far does not mean twice as different.
- A key moment is the 3-hour window where a topic's average share of active authors was highest, compared with its median window. It shows that a topic rose, not why.

## Run it yourself

To see the page with the data included here:

```sh
python -m http.server 8000 -d site
```

Then open http://localhost:8000.

To rebuild the map from new posts, use Python 3.12 or later. dbt looks for the posts in a folder named `bluesky-ai-raw/data`, next to this repository.

```sh
pip install -r requirements.txt -r requirements-dbt.txt -r requirements-topics.txt

# Bash. In PowerShell: $env:RAW_DIR = "../bluesky-ai-raw/data"
export RAW_DIR=../bluesky-ai-raw/data
python ingest/collect.py    # the first run only goes back 5 minutes

cd transform
dbt build
cd ..

python topics/embed.py
python topics/cluster.py    # writes data/work/topics.csv
```

Run `collect.py` regularly to build up data: Bluesky only keeps about 37 hours of stream. Topics need at least 200 posts, so a short collection will not produce any.

Then name each topic in `topics/names.csv` and write the public file:

```sh
python topics/export.py
```

## License

[MIT](LICENSE)
