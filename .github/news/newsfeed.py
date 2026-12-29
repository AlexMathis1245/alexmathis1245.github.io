"""Christian news headlines for Still Friday.

Used two ways:
  * by app.py, when you preview or publish from the Writing Desk;
  * by GitHub every morning (see .github/news/update_news.py in the published site),
    which swaps fresh headlines into the pages between the NEWS markers.

Only headlines, a short teaser and a link are shown. Every story opens on the publisher's own site.
Standard library only.
"""

import datetime
import email.utils
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET

# name, feed address, colour used for that outlet's labels
SOURCES = [
    ("Christianity Today", "https://www.christianitytoday.com/feed/", "#b3261e"),
    ("Religion News Service", "https://religionnews.com/feed/", "#0d7377"),
    ("The Christian Post", "https://www.christianpost.com/rss", "#2457a6"),
    ("EWTN News", "https://www.catholicnewsagency.com/rss/news.xml", "#7b3f91"),
    ("Relevant", "https://www.relevantmagazine.com/feed/", "#c4571b"),
    ("The Gospel Coalition", "https://www.thegospelcoalition.org/feed/", "#2e7d4f"),
]
COLORS = {n: c for n, _, c in SOURCES}
PER_SOURCE = 7
MAX_AGE_DAYS = 21
E = lambda s: html.escape(str(s))

MEDIA = "{http://search.yahoo.com/mrss/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"

START, END = "<!--NEWS-START-->", "<!--NEWS-END-->"
HOME_START, HOME_END = "<!--HOMENEWS-START-->", "<!--HOMENEWS-END-->"


def _plain(text, words=30):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s*The post .*? appeared first on .*$", "", " ".join(text.split()))
    w = text.split()
    return " ".join(w[:words]) + ("\u2026" if len(w) > words else "")


def _image(it):
    """The publisher's own picture for a story, if its feed offers one."""
    cands = []
    for tag in (MEDIA + "content", MEDIA + "thumbnail"):
        for m in it.iter(tag):
            if m.get("medium", "image") == "image" or re.search(r"\.(jpe?g|png|webp)", m.get("url", ""), re.I):
                cands.append(m.get("url", ""))
    for enc in it.iter("enclosure"):
        if (enc.get("type") or "").startswith("image"):
            cands.append(enc.get("url", ""))
    for text in (it.findtext(CONTENT + "encoded"), it.findtext("description")):
        m = re.search(r'<img[^>]+src=["\'](https://[^"\']+)', text or "")
        if m:
            cands.append(html.unescape(m.group(1)))
    for c in cands:
        if re.match(r"^https://[^\s\"'<>]+$", c or ""):
            return c
    return ""


def fetch_feed(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; StillFridayNews/1.0)"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read(4_000_000)
    if b"<!ENTITY" in data or b"<!DOCTYPE" in data[:2000]:
        raise ValueError("unexpected feed format")  # refuse entity tricks in someone else's XML
    root = ET.fromstring(data)
    items = []
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=MAX_AGE_DAYS)
    for it in root.iter("item"):
        title = _plain(it.findtext("title"), 40)
        link = (it.findtext("link") or "").strip()
        if not title or not re.match(r"^https?://", link):
            continue
        try:
            when = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "")
            if when.tzinfo is None:
                when = when.replace(tzinfo=datetime.timezone.utc)
        except (TypeError, ValueError):
            continue
        if when < cutoff:
            continue
        items.append({"title": title, "link": link, "when": when.isoformat(),
                      "excerpt": _plain(it.findtext("description"), 28), "image": _image(it)})
        if len(items) >= PER_SOURCE:
            break
    return items


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"updated": "", "sources": {}}


def refresh(cache):
    """Fetch every feed into cache. A feed that fails keeps its last headlines. Returns how many worked."""
    got = 0
    for name, url, _ in SOURCES:
        try:
            cache.setdefault("sources", {})[name] = fetch_feed(url)
            got += 1
        except Exception:
            pass
    if got:
        cache["updated"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return got


def items(cache):
    out = []
    for name, _, _ in SOURCES:
        for it in cache.get("sources", {}).get(name, []):
            out.append(dict(it, source=name))
    out.sort(key=lambda x: x["when"], reverse=True)
    # Lead with the newest story from each outlet so one source doesn't crowd the top.
    firsts, seen = [], set()
    for it in out:
        if it["source"] not in seen:
            seen.add(it["source"])
            firsts.append(it)
    return firsts + [it for it in out if it not in firsts]


def short_date(iso):
    try:
        d = datetime.datetime.fromisoformat(iso)
        return "%s %d" % (d.strftime("%b"), d.day)
    except ValueError:
        return ""


def updated_label(cache):
    try:
        u = datetime.datetime.fromisoformat(cache["updated"])
        try:
            from zoneinfo import ZoneInfo
            u = u.astimezone(ZoneInfo("America/Chicago"))
        except Exception:
            pass
        return "Updated %s %d, %d" % (u.strftime("%B"), u.day, u.year)
    except (KeyError, ValueError):
        return "Christian news"


def _pic(it, size=""):
    """The story's picture, or a block in the outlet's colour when there isn't one."""
    name = E(it["source"])
    if it.get("image"):
        return ('<div class="n-img %s"><img src="%s" alt="" loading="lazy" referrerpolicy="no-referrer" '
                'onerror="this.parentNode.classList.add(\'noimg\');this.remove()"><span class="n-fallback">%s</span></div>'
                % (size, E(it["image"]), name))
    return '<div class="n-img noimg %s"><span class="n-fallback">%s</span></div>' % (size, name)


def _meta(it):
    return '<p class="n-meta"><span class="n-src">%s</span><time>%s</time></p>' % (E(it["source"]), E(short_date(it["when"])))


def _card(it, cls=""):
    return """<article class="n-story n-card %s" data-src="%s" style="--c:%s">
  <a class="n-cover" href="%s" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">%s</a>
  <div class="n-text">%s<h3><a href="%s" target="_blank" rel="noopener">%s</a></h3>%s</div>
</article>""" % (cls, E(it["source"]), COLORS.get(it["source"], "#2c5d8f"), E(it["link"]), _pic(it), _meta(it),
                 E(it["link"]), E(it["title"]), '<p class="n-ex">%s</p>' % E(it["excerpt"]) if it.get("excerpt") else "")


def page_body(cache):
    """Everything on the News page that changes from day to day."""
    its = items(cache)
    names = [n for n, _, _ in SOURCES if any(i["source"] == n for i in its)]
    credits = ", ".join(names[:-1]) + (" and " + names[-1] if len(names) > 1 else (names[0] if names else ""))
    ticker = "".join('<a href="%s" target="_blank" rel="noopener" style="--c:%s"><b>%s</b>%s</a>'
                     % (E(i["link"]), COLORS.get(i["source"]), E(i["source"]), E(i["title"])) for i in its[:10])
    head = """<header class="news-band fullbleed">
  <div class="nb-inner">
    <p class="nb-line"><span>%s</span><span>Christian news from around the world</span></p>
    <h1>The <em>News</em></h1>
    <p class="nb-sub">Headlines from %s</p>
  </div>
  <div class="nm-colors" aria-hidden="true">%s</div>
  <div class="ticker" aria-label="Latest headlines"><span class="tk-label">Latest</span><div class="tk-track"><div class="tk-move">%s%s</div></div></div>
</header>""" % (E(updated_label(cache)), E(credits), "".join('<i style="background:%s"></i>' % c for _, _, c in SOURCES),
                ticker, ticker.replace('<a ', '<a aria-hidden="true" tabindex="-1" '))
    if not its:
        return head + '<p class="empty">Headlines are on their way.</p>'
    chips = '<button class="chip on" data-src="" style="--c:#13243a">All</button>' + "".join(
        '<button class="chip" data-src="%s" style="--c:%s"><i aria-hidden="true"></i>%s</button>' % (E(n), COLORS[n], E(n))
        for n in names)
    # The three stories at the top get pictures when any are available.
    pics = [i for i in its[:12] if i.get("image")]
    top = (pics + [i for i in its if i not in pics])[:3]
    lead, second = top[0], top[1:]
    rest = [i for i in its if i not in top]
    hero = """<section class="n-hero">
  <article class="n-story n-lead" data-src="%s" style="--c:%s">
    <a class="n-cover" href="%s" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">%s</a>
    <div class="n-over"><span class="n-flag">Top story</span>%s<h2><a href="%s" target="_blank" rel="noopener">%s</a></h2>%s</div>
  </article>
  <div class="n-second">%s</div>
</section>""" % (E(lead["source"]), COLORS.get(lead["source"]), E(lead["link"]), _pic(lead, "big"), _meta(lead),
                 E(lead["link"]), E(lead["title"]), '<p class="n-ex">%s</p>' % E(lead["excerpt"]) if lead.get("excerpt") else "",
                 "".join(_card(i, "n-mid") for i in second))
    mosaic = "".join(_card(i, "n-wide" if n % 7 == 3 else "") for n, i in enumerate(rest[:14]))
    desks = []
    for n in names:
        mine = [i for i in its if i["source"] == n][:4]
        rows = "".join('<li><a href="%s" target="_blank" rel="noopener">%s</a><time>%s</time></li>'
                       % (E(i["link"]), E(i["title"]), E(short_date(i["when"]))) for i in mine)
        desks.append('<section class="desk" style="--c:%s"><h3><i aria-hidden="true"></i>%s</h3><ol>%s</ol></section>'
                     % (COLORS[n], E(n), rows))
    return head + """
<div class="n-chips" role="group" aria-label="Filter by source">%s</div>
<div class="n-front">
%s
<h2 class="n-sec"><span>Around the church</span></h2>
<div class="n-mosaic">%s</div>
<h2 class="n-sec"><span>From each newsroom</span></h2>
<div class="n-desks">%s</div>
</div>
<div class="n-filtered" hidden></div>""" % (chips, hero, mosaic, "".join(desks))


def home_rows(cache, n=5):
    return "".join(
        '<li style="--c:%s"><span class="hn-src">%s</span><a href="%s" target="_blank" rel="noopener">%s</a><time>%s</time></li>'
        % (COLORS.get(i["source"], "#2c5d8f"), E(i["source"]), E(i["link"]), E(i["title"]), E(short_date(i["when"])))
        for i in items(cache)[:n])


def swap(text, start, end, inner):
    """Replace what sits between two markers. Returns text unchanged if the markers are missing."""
    a, b = text.find(start), text.find(end)
    if a == -1 or b == -1 or b < a:
        return text
    return text[: a + len(start)] + inner + text[b:]
