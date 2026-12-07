"""Turn an announcement page into a catalog record.

Two strategies:

* `heuristic()` reads dates, grades, cost and the registration link with patterns that work on
  Ukrainian and English announcements. It never invents a date: a record needs at least one
  explicit future date, an education keyword in the title and a mention of pupils or students.
* When an AI extractor is configured (see llm.py), pages the heuristics are unsure about are
  read by the model instead, which also writes a short Ukrainian summary.
"""
from datetime import date, timedelta
import re
from urllib.parse import urlsplit

from .model import make_id
from .text import MONTH, SCHOOL, STUDENT, convert, dates_in, en_date, EN_MONTH, grades_in, host_of, shorten, space, topics_for

HACKATHON = re.compile(r"хакатон|hackathon|techathon|game jam|ideathon", re.I)
WEBINAR = re.compile(r"вебінар|webinar|онлайн[- ]майстер[- ]клас|online workshop|онлайн-лекці|лекторій|відкрит\w+ лекці", re.I)
COURSE = re.compile(r"\bкурс|course|школа\b|school of|академі|summer school|літня школа|зимова школа|табір|camp|інтенсив|bootcamp", re.I)
OLYMPIAD = re.compile(r"олімпіад|olympiad", re.I)
CONTEST = re.compile(r"конкурс|турнір|змаганн|чемпіонат|competition|contest|challenge|tournament|прийом заявок", re.I)
PROGRAM = re.compile(r"стипенді|грант|програм[аиу] обміну|fellowship|scholarship|internship|стажуванн|exchange|програма для", re.I)
SUBJECT = re.compile("|".join(p.pattern for p in (HACKATHON, WEBINAR, COURSE, OLYMPIAD, CONTEST, PROGRAM)), re.I)
IGNORE = re.compile(r"підсумк|результат|переможц|призер|вітаємо|нагородж|скасован|архів|results|winners|congratulat|протокол|рейтинг учасників|фото|відео з|звіт"
                    r"|відвідал|відбул|провел[иа]\b|пройшл[аи]\b|пройшов|взяли участь|стали|здобул|took place|visited", re.I)
ADULTS = re.compile(r"учител|вчител|педагог|вихователь|методист|керівник\w* гуртк|освітян|teacher|educator", re.I)
FREE = re.compile(r"участь (?:у [^.]{0,40})?(?:є )?без(?:коштовн|оплатн|платн)|без(?:коштовн|оплатн|платн)\w* (?:участь|вебінар|хакатон|курс|навчання)|free (?:to attend|to join|to enter|entry|of charge|registration|online)|no (?:entry|registration) fee|is free\b", re.I)
FEE = re.compile(r"реєстраційн\w+ внес|організаційн\w+ внес|вартість участі|оплат\w+ участ|registration fee|entry fee|paid registration|\d+\s*(?:грн|uah|\$|usd|€)", re.I)
FORM_LABEL = re.compile(r"зареєстру|реєстрац|подати заявк|заявк|форма|register|apply|sign up|registration|подати робот|взяти участь|join", re.I)
FORM_HOSTS = {"forms.gle", "docs.google.com", "forms.office.com", "form.jotform.com", "forms.app", "typeform.com", "tally.so"}
OPEN_WORDS = re.compile(r"триває реєстрац|відкрито реєстрац|реєстраці[яю] відкрито|розпочат\w+ реєстрац|стартувала реєстрац|запрошу\w+ до участі|приймаються заявки|registration is open|applications are open|now open|apply now", re.I)
CLOSED_WORDS = re.compile(r"реєстраці[юя] завершено|прийом заявок завершено|registration (?:is|has) closed|applications? (?:are|is) closed|no longer accepting", re.I)
DEADLINE_UK = re.compile(rf"(?:реєстрац\w*|поданн\w+ (?:заявок|робіт|документів)|заявк\w+|прийом\w*|дедлайн|подати)[^.?!]{{0,120}}?\bдо\s+(\d{{1,2}})\s+({MONTH})(?:\s+(20\d{{2}}))?", re.I)
DEADLINE_EN = re.compile(rf"(?:deadline|apply by|register by|registration closes|applications close|due)[^.?!]{{0,60}}?\b({EN_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})", re.I)


def kind_of(title, text=""):
    probe = title
    for pattern, kind in ((HACKATHON, "hackathon"), (WEBINAR, "webinar"), (OLYMPIAD, "olympiad"),
                          (CONTEST, "contest"), (PROGRAM, "program"), (COURSE, "course")):
        if pattern.search(probe):
            return kind
    if text:
        return kind_of(text[:400])
    return "program"


def deadline_in(text, today):
    found = set()
    year = int(today[:4])
    for m in DEADLINE_UK.finditer(text):
        day, month, explicit = m.groups()
        try:
            value = convert(day, month, explicit or year)
            if not explicit and value < today:
                value = convert(day, month, year + 1)
            found.add(value)
        except ValueError:
            continue
    for m in DEADLINE_EN.finditer(text):
        try:
            found.add(en_date(m[1], m[2], m[3]))
        except (ValueError, StopIteration):
            continue
    future = sorted(d for d in found if d >= today)
    return future[0] if future else (max(found) if found else None)


def registration_link(page, trusted):
    for url, label in page.links:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.fragment or url.rstrip("/") == page.url.rstrip("/"):
            continue
        host = host_of(url)
        if (host in FORM_HOSTS or host in trusted) and FORM_LABEL.search(label or "") or host in FORM_HOSTS:
            return url
    return None


def heuristic(page, label, today, trusted=()):
    """Return (fields, confident) or (None, False) when the page is clearly not an opportunity."""
    title = space(page.heading or label)[:200]
    text = page.text[:60000]
    if (not title or len(title.split()) < 3 or IGNORE.search(title) or ADULTS.search(title)
            or not SUBJECT.search(title) or re.match(r"\d{1,2}[:.]\d{2}\b", title)):
        return None, False
    horizon = (date.fromisoformat(today) + timedelta(days=420)).isoformat()
    deadline = deadline_in(text, today)
    # Today's date on a news page is almost always the publication date, not the event.
    future = [d for d in dates_in(text) if today < d <= horizon]
    if deadline and not today <= deadline <= horizon:
        return None, False
    if CLOSED_WORDS.search(text) and not OPEN_WORDS.search(text):
        return None, False
    if not deadline and not future:
        return None, False
    audience = "school" if re.search(SCHOOL, text, re.I) else "student" if re.search(STUDENT, text, re.I) else None
    fields = {"title": title, "type": kind_of(title, text), "tags": topics_for(title, text[:3000])}
    if deadline:
        fields["deadline"] = deadline
    elif future:
        window = sorted(set(future))
        if len(window) <= 3 and (date.fromisoformat(window[-1]) - date.fromisoformat(window[0])).days <= 90:
            fields["start"], fields["end"] = window[0], window[-1]
        else:
            return None, False
    if audience:
        fields["audience"] = audience
    if grades := grades_in(text):
        fields["grades"] = grades
        fields["audience"] = "school"
    if FREE.search(text) and not FEE.search(text):
        fields["cost"] = "free"
    elif FEE.search(text) and not FREE.search(text):
        fields["cost"] = "paid"
    if link := registration_link(page, set(trusted)):
        fields["registration"] = link
    if re.search(r"онлайн|online|дистанційн|zoom|google meet", text[:20000], re.I):
        fields["format"] = "online" if not re.search(r"офлайн|очн\w+ етап|offline|in[- ]person", text[:20000], re.I) else "hybrid"
    summary = space(page.description)
    if summary and 30 < len(summary) < 400 and not summary.lower().startswith(title.lower()[:30]):
        fields["description"] = shorten(summary, 260)
    confident = bool(audience and (deadline or fields.get("start")) and (OPEN_WORDS.search(text) or fields.get("registration")))
    return fields, confident


def from_llm(result, today):
    if not result or not result.get("is_opportunity"):
        return None
    fields = {"title": space(result.get("title") or "")[:200], "type": result.get("type") or "program",
              "description": shorten(result.get("summary") or "", 260), "tags": result.get("topics") or []}
    for key in ("opens", "deadline", "start", "end"):
        value = result.get(key)
        if value and re.fullmatch(r"20\d{2}-\d{2}-\d{2}", value):
            try:
                fields[key] = date.fromisoformat(value).isoformat()
            except ValueError:
                pass
    last = fields.get("end") or fields.get("deadline") or fields.get("start")
    if not fields["title"] or (last and last < today):
        return None
    if not last and not result.get("ongoing"):
        return None
    if result.get("ongoing") and not last:
        fields["state"] = "ongoing"
    if result.get("audience") in {"school", "student", "adult", "all"}:
        fields["audience"] = result["audience"]
    lo, hi = result.get("grade_min"), result.get("grade_max")
    if isinstance(lo, int) and isinstance(hi, int) and 1 <= lo <= hi <= 12:
        fields["grades"] = [lo, hi]
    if result.get("format") in {"online", "offline", "hybrid"}:
        fields["format"] = result["format"]
    if result.get("cost") in {"free", "paid"}:
        fields["cost"] = result["cost"]
    for key, target in (("price", "price"), ("location", "location"), ("organizer", "organizer"), ("language", "language")):
        if result.get(key):
            fields[target] = space(result[key])[:140]
    if (link := result.get("registration_url")) and str(link).startswith("https://"):
        fields["registration"] = link
    return fields


def analyze(ctx, source, page, label=""):
    """Best-effort record for an announcement page, or None."""
    fields, confident = heuristic(page, label, ctx.today, ctx.trusted_hosts)
    via = "auto"
    if ctx.llm and not confident and (fields or SUBJECT.search(page.heading or label or "")):
        result = ctx.llm.extract(page.url, space(page.heading or label), page.text, ctx.today)
        if result is not None:
            fields, via = from_llm(result, ctx.today), "ai"
    if not fields:
        return None
    if via == "auto" and not (fields.get("audience") and (fields.get("deadline") or fields.get("start"))):
        return None
    record = {"id": make_id(source["id"], page.url), "organizer": source["name"], "url": page.url,
              "source": source["id"], "checked": ctx.today, "added": ctx.today, "discovered": True,
              "scope": source.get("scope", "national"), "via": via, **fields}
    record.setdefault("description", "Оголошення організатора. Перевір умови участі на офіційній сторінці.")
    if fields.get("registration") or fields.get("deadline"):
        record.setdefault("state", "open")
    if source.get("regions"):
        record["regions"] = source["regions"]
    if page.image.startswith("https://"):
        record["image"] = page.image
    return record
