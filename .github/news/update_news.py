"""Runs on GitHub (see workflows/pages.yml): swaps fresh headlines into the published pages."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import newsfeed  # noqa: E402

SITE = os.path.abspath(os.path.join(HERE, "..", ".."))
cache_file = os.path.join(HERE, "news-cache.json")
cache = newsfeed.load(cache_file)
got = newsfeed.refresh(cache)
print("Feeds fetched: %d of %d" % (got, len(newsfeed.SOURCES)))
if not got:
    sys.exit(0)  # keep yesterday's headlines rather than an empty page

jobs = [
    ("news/index.html", newsfeed.START, newsfeed.END, newsfeed.page_body(cache)),
    ("index.html", newsfeed.HOME_START, newsfeed.HOME_END, newsfeed.home_rows(cache)),
]
for rel, start, end, inner in jobs:
    path = os.path.join(SITE, rel)
    if not os.path.exists(path):
        continue
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new = newsfeed.swap(text, start, end, inner)
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    print("Updated", rel, "(changed)" if new != text else "(same)")
with open(cache_file, "w", encoding="utf-8") as f:
    json.dump(cache, f, ensure_ascii=False)
