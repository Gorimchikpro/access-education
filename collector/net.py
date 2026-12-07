"""Public fetches with per-origin robots checks, a polite per-host rate and an in-run cache."""
from dataclasses import dataclass, field
from html.parser import HTMLParser
from io import BytesIO
import json
from time import monotonic, sleep
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
import re
from pypdf import PdfReader

from .text import space

AGENT = "ACCESSCatalogBot"
LIMIT = 6_000_000
_host_guard = Lock()
_host_locks = {}
_last_request = {}


class Html(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chunks = []
        self.links = []
        self.ignore = []
        self.anchor = None
        self.heading = []
        self.in_heading = False
        self.description = ""
        self.image = ""
        self.feeds = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template", "noscript"):
            self.ignore.append(tag)
        if self.ignore:
            return
        if tag == "h1" and not self.heading:
            self.in_heading = True
        if tag == "meta":
            values = dict(attrs)
            if values.get("name") == "description" or values.get("property") == "og:description":
                self.description = self.description or values.get("content", "")
            if values.get("property") == "og:image" and values.get("content"):
                self.image = self.image or values["content"]
        if tag == "iframe":
            src = dict(attrs).get("src")
            if src:
                self.links.append((src, "вбудоване відео"))
        if tag == "link":
            values = dict(attrs)
            if values.get("type") in {"application/rss+xml", "application/atom+xml"} and values.get("href"):
                self.feeds.append(values["href"])
        if tag == "a":
            self.anchor = (dict(attrs).get("href") or "", [])

    def handle_endtag(self, tag):
        if self.ignore:
            if tag == self.ignore[-1]:
                self.ignore.pop()
            return
        if tag == "a" and self.anchor:
            self.links.append((self.anchor[0], space(" ".join(self.anchor[1]))))
            self.anchor = None
        if tag == "h1":
            self.in_heading = False

    def handle_data(self, data):
        if not self.ignore and data.strip():
            self.chunks.append(data)
            if self.in_heading:
                self.heading.append(data)
            if self.anchor:
                self.anchor[1].append(data)


@dataclass
class Page:
    url: str
    text: str
    links: list = field(default_factory=list)
    heading: str = ""
    description: str = ""
    feeds: list = field(default_factory=list)
    image: str = ""


class ManualRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Fetcher:
    def __init__(self):
        self.opener = build_opener(ManualRedirect())
        self.robots = {}
        self.cache = {}

    def request(self, url, pause=1.0):
        parts = urlsplit(url)
        host = parts.netloc
        with _host_guard:
            lock = _host_locks.setdefault(host, Lock())
        with lock:
            sleep(max(0, pause - (monotonic() - _last_request.get(host, 0))))
            _last_request[host] = monotonic()
        target = urlunsplit((parts.scheme, host, quote(parts.path, safe="/%:@!$&'()*+,;="),
                             quote(parts.query, safe="/?%:@!$&'()*+,;="), ""))
        return self.opener.open(Request(target, headers={"User-Agent": AGENT, "Accept-Language": "uk,en;q=0.8"}), timeout=20)

    def get_json(self, url):
        """Fetch a public JSON API (robots rules still apply)."""
        return json.loads(self.get(url, json_api=True).text)

    def robots_for(self, origin):
        if origin not in self.robots:
            robot = RobotFileParser()
            robot_url = origin + "/robots.txt"
            try:
                for _ in range(4):
                    try:
                        with self.request(robot_url) as response:
                            raw = response.read(512_001)
                            if len(raw) > 512_000:
                                raise ValueError("robots.txt exceeded size limit")
                            rules = raw.decode("utf-8-sig", errors="replace").splitlines()
                            robot.parse(rules)
                            # Python 3.12's parser uses prefix rules. Honor wildcard
                            # disallows conservatively, including bot-specific groups.
                            robot.wildcard_disallows = [
                                "^" + re.escape(value.removesuffix("$")).replace(r"\*", ".*")
                                + ("$" if value.endswith("$") else "")
                                for line in rules
                                if (name := line.split("#", 1)[0].partition(":"))[0].strip().lower() == "disallow"
                                if (value := name[2].strip()) and ("*" in value or value.endswith("$"))
                            ]
                        break
                    except HTTPError as exc:
                        if exc.code not in (301, 302, 303, 307, 308) or not exc.headers.get("Location"):
                            raise
                        robot_url = urljoin(robot_url, exc.headers["Location"])
                        if urlsplit(robot_url).scheme != "https":
                            raise ValueError("non-HTTPS robots redirect")
                else:
                    raise ValueError("too many robots redirects")
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                robot.parse([])
            self.robots[origin] = robot
        return self.robots[origin]

    def get(self, url, pdf=False, xml=False, json_api=False, source_html=False):
        """Fetch a page; source_html=True returns the HTML source itself as Page.text."""
        key = (url, pdf, xml, json_api, source_html)
        if key in self.cache:
            return self.cache[key]
        target = url
        for _ in range(5):
            parts = urlsplit(target)
            if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
                raise ValueError("unsupported URL")
            robot = self.robots_for(f"{parts.scheme}://{parts.netloc}")
            location = parts.path + ("?" + parts.query if parts.query else "")
            if not robot.can_fetch(AGENT, target) or any(
                re.search(pattern, location) for pattern in getattr(robot, "wildcard_disallows", ())
            ):
                raise PermissionError("robots.txt disallows collection")
            try:
                with self.request(target, max(1, robot.crawl_delay(AGENT) or 1)) as response:
                    expected = ("application/pdf",) if pdf else (
                        ("application/xml", "text/xml", "application/rss+xml", "application/atom+xml")
                        if xml else ("application/json",) if json_api else ("text/html", "application/xhtml+xml"))
                    if response.headers.get_content_type() not in expected:
                        raise ValueError("unexpected source content type")
                    raw = response.read(LIMIT + 1)
                    if len(raw) > LIMIT:
                        raise ValueError("source exceeded size limit")
                    if pdf:
                        reader = PdfReader(BytesIO(raw))
                        if reader.is_encrypted or len(reader.pages) > 40:
                            raise ValueError("unsupported regulation PDF")
                        page = Page(target, space(" ".join(p.extract_text() or "" for p in reader.pages)))
                    elif xml or json_api or source_html:
                        page = Page(target, raw.decode(response.headers.get_content_charset() or "utf-8-sig", errors="replace"))
                    else:
                        parser = Html()
                        parser.feed(raw.decode(response.headers.get_content_charset() or "utf-8", errors="replace"))
                        page = Page(target, space(" ".join(parser.chunks)),
                                    [(urljoin(target, href), label) for href, label in parser.links if href],
                                    space(" ".join(parser.heading)), parser.description,
                                    [urljoin(target, feed) for feed in parser.feeds],
                                    urljoin(target, parser.image) if parser.image else "")
                self.cache[key] = page
                return page
            except HTTPError as exc:
                if exc.code not in (301, 302, 303, 307, 308) or not exc.headers.get("Location"):
                    raise
                target = urljoin(target, exc.headers["Location"])
        raise ValueError("too many redirects")
