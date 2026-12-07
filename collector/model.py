"""Catalog record schema: normalisation, derived fields and validation."""
from datetime import date
from hashlib import sha256
import re
from urllib.parse import urlsplit

from .text import shorten, space, topics_for, youtube_link

TYPES = {"olympiad", "contest", "hackathon", "course", "webinar", "program"}
# adult = 18+ only (most international hackathons and professional IT events)
AUDIENCES = {"school", "student", "adult", "all"}
SCOPES = {"regional", "national", "global"}
FORMATS = {"online", "offline", "hybrid"}
COSTS = {"free", "paid"}
STATES = {"open", "closed", "ongoing", "upcoming"}
CATEGORIES = {"olympiad", "tech", "science", "creative", "finance", "program", "international", "initiative"}
MODES = {"individual", "team", "school", "either"}
DATE_FIELDS = ("checked", "added", "deadline", "opens", "start", "end")
LIST_FIELDS = ("tags", "skills", "goals", "regions", "stages", "applicationSteps")


class Invalid(ValueError):
    pass


def make_id(prefix, *parts):
    key = sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12]
    return f"{prefix}-{key}"


def public_url(url):
    parts = urlsplit(url or "")
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise Invalid(f"catalog URLs must be public HTTPS links: {url!r}")
    return url


def derive_type(o):
    """Map legacy kind/activity/category fields onto the single `type` field."""
    if o.get("type") in TYPES:
        return o["type"]
    if o.get("activity") in {"hackathon", "webinar"}:
        return o["activity"]
    if o.get("kind") == "course":
        return "course"
    if o.get("kind") == "olympiad":
        return "olympiad" if o.get("category") == "olympiad" or re.search(r"олімпіад|olympiad", o.get("title", ""), re.I) else "contest"
    return "program"


def derive_category(o):
    if o.get("category") in CATEGORIES:
        return o["category"]
    tags = set(o.get("tags") or [])
    if o["type"] == "olympiad":
        return "olympiad"
    if tags & {"Програмування", "Інформатика", "Штучний інтелект", "Дані", "Блокчейн", "Ігри"} or o["type"] == "hackathon":
        return "tech"
    if tags & {"Фізика", "Хімія", "Біологія", "Астрономія", "Екологія", "Інженерія"}:
        return "science"
    if tags & {"Мистецтво", "Література"}:
        return "creative"
    return "program"


def derive_audience(o):
    if o.get("audience") in AUDIENCES:
        return o["audience"]
    if o.get("grades") or o.get("gradeOptions") or (o.get("age") and o["age"][1] <= 19):
        return "school"
    return "school" if o["type"] in {"olympiad", "contest"} else "all"


def normalize(raw, default_audience=None):
    """Return a cleaned copy of a record with derived fields filled in."""
    o = {k: v for k, v in raw.items() if v not in (None, "", [])}
    o["title"] = space(o.get("title", ""))[:200]
    o["description"] = shorten(o.get("description", ""), 320)
    o["organizer"] = space(o.get("organizer", ""))[:140]
    o["type"] = derive_type(o)
    if "tags" not in o:
        o["tags"] = topics_for(o["title"], o.get("description", ""))
    o["tags"] = list(dict.fromkeys(t for t in o["tags"] if isinstance(t, str) and t.strip()))
    o["category"] = derive_category(o)
    if default_audience and "audience" not in o:
        o["audience"] = default_audience
    o["audience"] = derive_audience(o)
    # `kind` is kept for older clients and search aliases.
    o.setdefault("kind", "course" if o["type"] in {"course", "webinar"} else "olympiad" if o["type"] in {"olympiad", "contest", "hackathon"} else "other")
    if o["type"] in {"hackathon", "webinar"}:
        o["activity"] = o["type"]
    return o


def validate(o, source_ids):
    for key in ("id", "title", "organizer", "url", "source", "checked", "added", "scope", "type"):
        if not o.get(key):
            raise Invalid(f"missing {key}: {o.get('id')}")
    if not re.fullmatch(r"[a-z0-9-]{2,90}", o["id"]):
        raise Invalid(f"invalid ID: {o['id']}")
    if o["source"] not in source_ids:
        raise Invalid(f"unknown source {o['source']} for {o['id']}")
    for field, allowed in (("type", TYPES), ("audience", AUDIENCES), ("scope", SCOPES), ("format", FORMATS),
                           ("cost", COSTS), ("state", STATES), ("category", CATEGORIES), ("applicationMode", MODES)):
        if field in o and o[field] not in allowed:
            raise Invalid(f"invalid {field} {o[field]!r}: {o['id']}")
    for field in LIST_FIELDS:
        if field in o and (not isinstance(o[field], list) or any(not isinstance(x, str) or not x.strip() for x in o[field])):
            raise Invalid(f"invalid {field}: {o['id']}")
    for field, maximum in (("age", 99), ("grades", 12)):
        if field in o:
            bounds = o[field]
            if not isinstance(bounds, list) or len(bounds) != 2 or not all(type(n) is int for n in bounds) or not 1 <= bounds[0] <= bounds[1] <= maximum:
                raise Invalid(f"invalid {field} range: {o['id']}")
    if "gradeOptions" in o and (not isinstance(o["gradeOptions"], list) or any(type(n) is not int or not 1 <= n <= 12 for n in o["gradeOptions"])):
        raise Invalid(f"invalid grade options: {o['id']}")
    for key in DATE_FIELDS:
        if key in o and date.fromisoformat(o[key]).isoformat() != o[key]:
            raise Invalid(f"invalid {key}: {o['id']}")
    if o.get("end", "9999") < o.get("start", "") or o.get("deadline", "9999") < o.get("opens", ""):
        raise Invalid(f"inverted dates: {o['id']}")
    public_url(o["url"])
    for key in ("registration", "image"):
        if o.get(key):
            public_url(o[key])
    if o.get("video") and not youtube_link(o["video"]):
        raise Invalid(f"invalid YouTube link: {o['id']}")
    for variant in o.get("variants", []):
        if not isinstance(variant, dict) or not variant.get("label"):
            raise Invalid(f"invalid variant: {o['id']}")
        if variant.get("url"):
            public_url(variant["url"])
    return o


def last_day(o):
    """The last date on which a record is still useful, or None if it is open-ended."""
    if o.get("end"):
        return o["end"]
    if o.get("deadline"):
        return max(o["deadline"], o.get("start", ""))
    if o.get("start") and o["type"] in {"webinar", "contest", "olympiad", "hackathon"}:
        return o["start"]
    return None
