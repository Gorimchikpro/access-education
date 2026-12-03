"""Read public publishers' feeds and follow relevant official announcements."""
from datetime import date
import logging
import re
from html import unescape
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from .adapters import MONTH, Review, convert
from .discovery import SCHOOL, source_record, tags_for, youtube_link
from .http_source import Html, space
from .youtube_api import youtube_query

HACKATHON = re.compile(r"хакатон|hackathon|techathon", re.I)
WEBINAR = re.compile(r"вебінар|webinar|онлайн[- ]майстер[- ]клас|online workshop", re.I)
SUBJECT = re.compile(r"олімпіад|турнір|конкурс|olympiad|competition|contest|"+HACKATHON.pattern+"|"+WEBINAR.pattern, re.I)
FREE = re.compile(r"участь (?:є )?без(?:коштовна|оплатна|платна)|без(?:коштовн[аи],? |оплатн[аи] |платн[аи] )(?:участь|вебінар|хакатон)|free (?:to attend|to join|to enter|entry|webinar|online hackathon)|no (?:entry|registration) fee", re.I)
FEE = re.compile(r"реєстраційн(?:ий внесок|а плата)|вартість участі|paid registration|registration fee", re.I)
NOTICE = re.compile(r"школяр|учнів|старшоклас|реєстрац|заявк|register|school|20\d{2}", re.I)
IGNORE = re.compile(r"підсумки|результати|переможц|студентськ|викладач|призер|скасован|архів|results|winners", re.I)
VIDEO_LESSON = re.compile(r"урок|лекці|курс|майстер-клас|розбір задач|tutorial|lecture|lesson", re.I)
FORM_LABEL = re.compile(r"зареєстру|подати заявк|форма реєстрац|register|apply|registration form|подати робот|реєстрація тут", re.I)
OPEN_WORDS = re.compile(r"триває реєстрац|відкрито реєстрац|реєстраці[яю] відкрито|можна зареєструвати|registration is open|applications are open", re.I)
CLOSED_WORDS = re.compile(r"реєстраці[юя] завершено|registration (?:is|has) closed|no longer accepting", re.I)


def local_name(element):
    return element.tag.rsplit("}", 1)[-1]


def node_text(element):
    return space(" ".join(element.itertext()))


def text_field(node, *keys):
    return next((node_text(child) for child in node if local_name(child) in keys), "")


def parse_feed(content):
    try:
        tree = ET.fromstring(content)
    except ET.ParseError as exc:
        raise Review("invalid public feed") from exc
    if local_name(tree) not in {"rss", "feed", "RDF"}:
        raise Review("unexpected feed format")
    items = []
    for node in list(tree.iter())[:4000]:
        if local_name(node) not in {"item", "entry"}:
            continue
        link = next((child.get("href") or node_text(child) for child in node
                     if local_name(child) == "link" and child.get("rel", "alternate") == "alternate"), "")
        title = text_field(node, "title")
        if link and title:
            description = next((node_text(child) for child in node.iter()
                                if local_name(child) in {"description", "summary", "content"}), "")
            items.append((link, title, description))
        if len(items) >= 60:
            break
    return items


def host_of(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def approved_link(url, hosts):
    parts = urlsplit(url)
    return parts.scheme == "https" and host_of(url) in hosts and not parts.username and not parts.password


def strip_html(html):
    parser = Html()
    parser.feed(html)
    return space(" ".join(parser.chunks))


def registration_date(text):
    dates = set()
    for match in re.finditer(rf"(?:реєстрац\w*|поданн\w+ (?:заявок|робіт)|заявк\w+ прийма\w+)[^.?!]{{0,110}}?\bдо\s+(\d{{1,2}})\s+({MONTH})\s+(20\d{{2}})", text, re.I):
        try:
            dates.add(convert(*match.groups()))
        except ValueError:
            pass
    return next(iter(dates)) if len(dates) == 1 else None


def contest_record(fetch, source, link, label, as_of, trusted_hosts):
    article = fetch.get(link)
    title = article.heading or label
    if len(title) > 180 or not SUBJECT.search(title) or IGNORE.search(title) or not re.search(SCHOOL, article.text, re.I):
        return None
    deadline = registration_date(article.text)
    registration = next((url for url, label in article.links
                         if FORM_LABEL.search(label) and approved_link(url, trusted_hosts)
                         and not urlsplit(url).fragment and url != article.url), None)
    if not deadline or deadline < as_of or not registration or CLOSED_WORDS.search(article.text):
        return None
    # A dated window by itself does not prove that registration has already opened.
    if not OPEN_WORDS.search(article.text):
        return None
    webinar = bool(WEBINAR.search(title))
    hackathon = bool(HACKATHON.search(title))
    row = {**source_record(source, article.url, as_of), "title": title,
           "description": "Оголошення про онлайн-заняття для школярів." if webinar else "Актуальне оголошення про шкільне змагання.",
           "kind": "course" if webinar else "olympiad", "category": "program" if webinar else "tech" if hackathon else "olympiad", "tags": tags_for(title),
           "scope": source.get("scope", "national"), "deadline": deadline,
           "state": "open", "registration": registration}
    if webinar or hackathon:
        row["activity"] = "webinar" if webinar else "hackathon"
    if FREE.search(article.text) and not FEE.search(article.text):
        row["cost"] = "free"
    if "cost" not in row:
        return None
    if source.get("regions"):
        row["regions"] = source["regions"]
    grades = re.search(r"(\d{1,2})\s*[–—-]\s*(\d{1,2})\s+клас", article.text, re.I)
    if grades and 1 <= int(grades[1]) <= int(grades[2]) <= 12:
        row["grades"] = [int(grades[1]), int(grades[2])]
    return row


def monitor(fetch, source, known, as_of):
    allowed = {host_of(source["url"]), *(host_of(url) for url in source.get("indices", ()))}
    forms = allowed | {"forms.gle", "docs.google.com", "forms.office.com", "jasu-international.forms.app",
                       "form.jotform.com", "brama.uoi.ua"}
    pages, feeds = [], list(source.get("rss", ()))
    for url in [source["url"], *source.get("indices", ())][:4]:
        try:
            page = fetch.get(url)
            pages.append(page)
            feeds.extend(page.feeds)
        except (ValueError, OSError) as exc:
            logging.warning("%s index %s: %s", source["id"], urlsplit(url).path, exc)
    articles = {}
    for feed in list(dict.fromkeys(feeds))[:3]:
        if not approved_link(feed, allowed):
            continue
        try:
            for url, title, _ in parse_feed(fetch.get(feed, xml=True).text):
                articles[url] = title
        except (ValueError, OSError) as exc:
            logging.warning("%s feed: %s", source["id"], exc)
    for page in pages:
        for url, label in page.links:
            if SUBJECT.search(label) and NOTICE.search(label):
                articles.setdefault(url, label)
    if not pages and not articles:
        raise Review("no accessible official index or feed")
    pending, published = [], []
    shortlist = []
    for url, label in articles.items():
        if not approved_link(url, allowed) or urlsplit(url).fragment or not SUBJECT.search(label) or IGNORE.search(label):
            continue
        if url.rstrip("/") in known or url.rstrip("/") == source["url"].rstrip("/") or len(label) > 220:
            continue
        shortlist.append((url, label))
    shortlist.sort(key=lambda item: not bool(re.search(r"реєстрац|register|запрошуємо", item[1], re.I)))
    for position, (url, label) in enumerate(shortlist[:20]):
        try:
            row = contest_record(fetch, source, url, label, as_of, forms) if position < 4 else None
        except (ValueError, OSError) as exc:
            logging.warning("%s article: %s", source["id"], exc)
            row = None
        if row:
            published.append(row)
        else:
            pending.append({"url": url, "title": label, "source": source["id"], "status": "pending_review"})
    return published, pending


def youtube_feed(fetch, source, known, as_of, trusted_sites):
    channel = source["youtube"]
    if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel):
        raise Review("invalid YouTube channel ID")
    try:
        feed = fetch.get("https://www.youtube.com/feeds/videos.xml?channel_id="+channel, xml=True)
        items = parse_feed(feed.text)
    except (OSError, ValueError):
        items = [(url, unescape(title), desc) for url,title,desc,owner in youtube_query(channel=channel)
                 if owner == channel]
    if not items:
        raise Review("no entries in public YouTube channel feed")
    rows, pending = [], []
    for url, title, desc in items[:15]:
        video = youtube_link(url)
        if not video or video in known or len(title) > 180:
            continue
        if SUBJECT.search(title):
            for link in re.findall(r"https://[^\s<>]+", strip_html(desc)):
                link = link.rstrip(".,);»")
                if approved_link(link, trusted_sites) and link.rstrip("/") not in known:
                    pending.append({"url": link, "title": title, "source": source["id"],
                                    "status": "pending_review", "foundVia": video})
        tags = tags_for(title)
        if not tags or not VIDEO_LESSON.search(title) or IGNORE.search(title):
            continue
        rows.append({**source_record(source, video, as_of), "title": title,
                     "description": "Навчальне відео з офіційного каналу.",
                     "kind": "course", "category": "program", "tags": tags, "scope": "global",
                     "format": "online", "state": "ongoing", "cost": "free", "video": video, "series": source["name"]})
    return rows, pending


def search_youtube(source, known, trusted_sites, as_of):
    pending, seen = [], set()
    year = int(as_of[:4]) + (as_of[5:7] >= "09")
    for phrase in (f"учнівська олімпіада реєстрація МАН конкурс {year}",
                   "олімпіада програмування школярі реєстрація Україна",
                   f"school olympiad international registration students {year}",
                   "курс уроки школярі Всеукраїнська школа онлайн математика інформатика"):
        for url, title, description, _ in youtube_query(phrase=phrase, recent=True):
            if IGNORE.search(title) or not (SUBJECT.search(title) or VIDEO_LESSON.search(title)):
                continue
            video = youtube_link(url)
            if not video:
                continue
            for link in re.findall(r"https://[^\s<>]+", strip_html(description)):
                link = link.rstrip(".,);»")
                if not approved_link(link, trusted_sites) or link in seen or link.rstrip("/") in known:
                    continue
                seen.add(link)
                pending.append({"url":link, "title":unescape(title)[:180], "source":source["id"],
                                "status":"pending_review", "foundVia":video})
    return [], pending
