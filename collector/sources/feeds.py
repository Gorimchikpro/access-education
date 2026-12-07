"""News pages, RSS/Atom feeds, the DOU events calendar and YouTube."""
from datetime import datetime, timedelta, timezone
from html import unescape
import json
import logging
import os
import re
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from . import Skip, base, make_record_id, plugin
from .ukraine import follow
from ..extract import FREE, IGNORE, SUBJECT, WEBINAR, HACKATHON, kind_of
from ..net import Html
from ..text import MONTH, SCHOOL, STUDENT, convert, host_of, shorten, space, topics_for, youtube_link

def dou_audience(heading, text):
    """DOU is a calendar for IT professionals: events are for adults unless they say otherwise."""
    probe = f"{heading} {text[:1500]}"
    if re.search(SCHOOL, probe, re.I):
        return "school"
    return "student" if re.search(STUDENT, probe, re.I) else "adult"


NOTICE = re.compile(r"школяр|учн|старшоклас|студент|реєстрац|заявк|запрошу|register|apply|school|students|20\d{2}", re.I)


def local_name(element):
    return element.tag.rsplit("}", 1)[-1]


def node_text(element):
    return space(" ".join(element.itertext()))


def parse_feed(content):
    try:
        tree = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError("invalid public feed") from exc
    if local_name(tree) not in {"rss", "feed", "RDF"}:
        raise ValueError("unexpected feed format")
    items = []
    for node in tree.iter():
        if local_name(node) not in {"item", "entry"}:
            continue
        link = next((child.get("href") or node_text(child) for child in node
                     if local_name(child) == "link" and child.get("rel", "alternate") == "alternate"), "")
        title = next((node_text(child) for child in node if local_name(child) == "title"), "")
        description = next((" ".join(child.itertext()) for child in node.iter()
                            if local_name(child) in {"description", "summary", "content"}), "")
        if link and title:
            items.append((link.strip(), title, description))
        if len(items) >= 80:
            break
    return items


def strip_html(html):
    parser = Html()
    parser.feed(html)
    return space(" ".join(parser.chunks))


@plugin("announcements")
def announcements(ctx, source, options):
    """Scan a publisher's news pages and feeds, then read the relevant announcements."""
    allowed = {host_of(source["url"]), *(host_of(url) for url in source.get("indices", ()))}
    pages, feeds, articles = [], list(source.get("rss", ())), {}
    for url in [source["url"], *source.get("indices", ())][:4]:
        try:
            page = ctx.fetch.get(url)
            pages.append(page)
            feeds.extend(page.feeds)
        except (ValueError, OSError) as exc:
            logging.info("%s index %s: %s", source["id"], urlsplit(url).path, exc)
    for feed in list(dict.fromkeys(feeds))[:3]:
        if host_of(feed) not in allowed:
            continue
        try:
            for url, title, _ in parse_feed(ctx.fetch.get(feed, xml=True).text):
                articles.setdefault(url, title)
        except (ValueError, OSError) as exc:
            logging.info("%s feed: %s", source["id"], exc)
    for page in pages:
        for url, label in page.links:
            if SUBJECT.search(label) and NOTICE.search(label):
                articles.setdefault(url, label)
    if not pages and not articles:
        raise ValueError("no accessible official index or feed")
    shortlist = {}
    for url, label in articles.items():
        label = space(label)
        parts = urlsplit(url)
        if parts.scheme != "https" or host_of(url) not in allowed or parts.fragment:
            continue
        if not SUBJECT.search(label) or IGNORE.search(label) or len(label) > 250:
            continue
        if url.rstrip("/") in ctx.known or url.rstrip("/") == source["url"].rstrip("/"):
            continue
        shortlist[url] = label
    ordered = dict(sorted(shortlist.items(), key=lambda item: not re.search(r"реєстрац|register|запрошу|прийом заявок|оголошу", item[1], re.I)))
    return follow(ctx, source, ordered, options.get("limit", 8))


@plugin("dou-calendar")
def dou_calendar(ctx, source, options):
    """Free online events and contests from the DOU IT calendar feed."""
    items = parse_feed(ctx.fetch.get("https://dou.ua/calendar/feed/", xml=True).text)
    rows = []
    for url, title, html in items:
        text = strip_html(unescape(html))
        when = re.search(rf"Дата:\s*(\d{{1,2}})(?:\s*[–—-]\s*(\d{{1,2}}))?\s+({MONTH})", text, re.I)
        place = re.search(r"Місце:\s*(.+?)(?:\s{2,}|$|Вартість|Реєстрація)", text)
        price = re.search(r"Вартість:\s*([^.]{1,60})", text)
        if not when:
            continue
        year = int(ctx.today[:4])
        try:
            start = convert(when[1], when[3], year)
            if start < ctx.today and int(ctx.today[5:7]) >= 11:
                start = convert(when[1], when[3], year + 1)
            end = convert(when[2], when[3], start[:4]) if when[2] else start
        except ValueError:
            continue
        if end < ctx.today:
            continue
        free = bool(FREE.search(text) or (price and re.search(r"безкоштовн|free|0 грн", price[1], re.I)))
        paid = bool(price and re.search(r"\d", price[1]) and not free)
        online = bool(re.search(r"онлайн|online|youtube|zoom", (place[1] if place else "") + " " + title, re.I))
        heading = re.sub(rf",\s*\d{{1,2}}(?:\s*[–—-]\s*\d{{1,2}})?\s+({MONTH})(?:,\s*[^,]+)?$", "", unescape(title)).strip()
        heading = re.sub(r"^[^\w«\"']+", "", heading)
        kind = "hackathon" if HACKATHON.search(heading) else "contest" if re.search(r"конкурс|contest|challenge|змаганн", heading, re.I) else "webinar"
        if kind == "webinar" and not online:
            continue  # in-person meetups are out of scope; online talks become webinars
        description = shorten(re.sub(r"^.*?(?:Місце:[^.]*?\s)(?=[А-ЯІЇЄA-Z])", "", text), 240)
        row = base(source, url, ctx, make_record_id("dou", url), title=heading, type=kind, organizer="DOU",
                   description=description or "Онлайн-подія з IT-календаря DOU.", tags=topics_for(heading, text[:600]) or ["Програмування"],
                   scope="national", format="online" if online else "offline", start=start, end=end,
                   state="upcoming", audience=dou_audience(heading, text), language="Українська", registration=url, series="IT-події DOU")
        if free:
            row["cost"] = "free"
        elif paid:
            row.update(cost="paid", price=space(price[1]))
        if not online and place:
            row["location"] = space(place[1])[:80]
        rows.append(row)
    return rows, []


def youtube_query(*, phrase=None, channel=None, recent=False):
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise Skip("no YouTube Data API key configured")
    query = {"key": key, "part": "snippet", "type": "video", "maxResults": 18}
    if channel:
        query.update(channelId=channel, order="date")
    if phrase:
        query.update(q=phrase, order="relevance", relevanceLanguage="uk")
    if recent:
        query["publishedAfter"] = (datetime.now(timezone.utc) - timedelta(days=150)).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        with urlopen(Request("https://www.googleapis.com/youtube/v3/search?" + urlencode(query), headers={"Accept": "application/json"}), timeout=15) as response:
            data = json.loads(response.read(2_000_000))
    except (URLError, ValueError) as exc:
        # Never log the URL: it carries the key.
        raise ValueError(f"YouTube Data API request failed ({getattr(exc, 'code', type(exc).__name__)})") from None
    return [("https://www.youtube.com/watch?v=" + item["id"]["videoId"], unescape(item["snippet"]["title"]),
             item["snippet"].get("description", ""), item["snippet"].get("channelId"))
            for item in data.get("items", []) if item.get("id", {}).get("videoId") and item.get("snippet", {}).get("title")]


LESSON = re.compile(r"урок|лекці|курс|майстер-клас|розбір задач|tutorial|lecture|lesson", re.I)


@plugin("youtube-channel")
def youtube_channel(ctx, source, options):
    channel = options["channel"]
    try:
        items = parse_feed(ctx.fetch.get("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel, xml=True).text)
    except (OSError, ValueError):
        items = [(u, t, d) for u, t, d, owner in youtube_query(channel=channel) if owner == channel]
    rows = []
    for url, title, _ in items[:20]:
        video = youtube_link(url)
        tags = topics_for(title)
        if not video or video in ctx.known or len(title) > 180 or not tags or not LESSON.search(title) or IGNORE.search(title):
            continue
        rows.append(base(source, video, ctx, make_record_id(source["id"], video), title=title, type="course",
                         description="Відеоурок з офіційного каналу.", tags=tags, scope="national", format="online",
                         state="ongoing", cost="free", video=video, series=source["name"], audience="all"))
    return rows, []


@plugin("youtube-search")
def youtube_search(ctx, source, options):
    pending, seen = [], set()
    year = int(ctx.today[:4]) + (ctx.today[5:7] >= "09")
    for phrase in (f"учнівська олімпіада реєстрація {year}", "хакатон для школярів Україна реєстрація",
                   f"school olympiad international registration students {year}", "безкоштовний курс для школярів"):
        for url, title, description, _ in youtube_query(phrase=phrase, recent=True):
            if IGNORE.search(title) or not SUBJECT.search(title):
                continue
            for link in re.findall(r"https://[^\s<>]+", strip_html(description)):
                link = link.rstrip(".,);»")
                if host_of(link) in ctx.trusted_hosts and link not in seen and link.rstrip("/") not in ctx.known:
                    seen.add(link)
                    pending.append({"url": link, "title": title[:180], "source": source["id"], "status": "pending_review", "foundVia": youtube_link(url)})
    return [], pending
