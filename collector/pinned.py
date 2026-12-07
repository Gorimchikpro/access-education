"""Refreshers for hand-curated records: each re-reads the organiser's page and updates dates.

A record opts in with `"refresh": "<name>"` in data/editorial.json. The season year is taken
from the record ID suffix (for example `bober-2026`), so nothing here is tied to one year.
"""
from datetime import date, datetime
import re
from urllib.parse import urlsplit

from .text import DASH, MONTH, convert
from .net import Page


class Review(ValueError):
    """The page no longer contains the evidence the refresher expects."""


def required(match, field):
    if match is None:
        raise Review(f"missing expected evidence: {field}")
    return match


def season(item):
    year = item["id"].rsplit("-", 1)[-1]
    if not re.fullmatch(r"20\d{2}", year):
        raise Review("record ID has no season year")
    return int(year)


def man(page, item):
    text = page.text.lower()
    span = required(re.search(rf"дати проведення\s*:\s*(\d{{1,2}}) ({MONTH})(?: (20\d\d))?\s*{DASH}\s*(\d{{1,2}}) ({MONTH}) (20\d\d)", text), "dated season")
    start_day, start_month, start_year, end_day, end_month, end_year = span.groups()
    if item.get("end") and end_year != item["end"][:4]:
        raise Review("source switched seasons")
    grades = required(re.search(rf"вік\s*:\s*(\d{{1,2}})\s*{DASH}\s*(\d{{1,2}})\s+класи", text), "grades")
    return {"start": convert(start_day, start_month, start_year or end_year),
            "end": convert(end_day, end_month, end_year), "grades": list(map(int, grades.groups()))}


def nenc(page, item):
    text = page.text.lower()
    year = season(item)
    required(re.search(rf"{year - 1}\s*/\s*{year}", text), "season identity")
    deadline = required(re.search(rf"до (\d(?:\s*\d)?) ({MONTH}) (2\s*0\s*\d\s*\d) року зареєструватись", text), "registration deadline")
    age = required(re.search(r"віком від (\d+) до (\d+) років", text), "age range")
    grades = required(re.search(rf"\(\s*(\d+)\s*{DASH}\s*(\d+)\s*класи", text), "grades")
    day, month, deadline_year = deadline.groups()
    return {"deadline": convert(day.replace(" ", ""), month, deadline_year.replace(" ", "")), "age": list(map(int, age.groups())),
            "grades": list(map(int, grades.groups())), "format": "online"}


def nss(page, item):
    text = page.text.lower()
    year = season(item)
    required(re.search(rf"isdc {year}\b", text), "season anchor")
    required(re.search(r"open each december.{0,90}deadline of february 15", text), "annual dates")
    required(re.search(r"up to 12th grade", text), "grade limit")
    return {"deadline": date(year, 2, 15).isoformat(), "grades": [1, 12]}


def prometheus(page, item):
    text = page.text.lower().replace("’", "'")
    required(re.search("cs50", text), "course identity")
    required(re.search("доступно постійно", text), "ongoing enrollment")
    required(re.search("безкоштовно|безплатно", text), "free participation")
    patch = {"state": "ongoing", "cost": "free", "format": "online"}
    if item.get("language") == "Українська":
        required(re.search(r"мова курсу українська|українськ\w+ (переклад|мов)", text), "language")
    return patch


def olimpis(page, item):
    text = page.text.lower()
    year = season(item)
    m = required(re.search(rf"олімпіс {year}\s*{DASH}\s*весняна сесія\s*:?.{{0,150}}?з (\d{{1,2}}) до (\d{{1,2}}) ({MONTH}) {year} р", text), "spring dates")
    start, end, month = m.groups()
    required(re.search(rf"реєстрація учнів відбувається до закінчення конкурсів\s*{DASH}\s*{end} {month}", text), "registration deadline")
    return {"start": convert(start, month, year), "end": convert(end, month, year), "deadline": convert(end, month, year)}


def code(page, item):
    text = page.text.lower()
    required(re.search(r"hour of ai", text), "program identity")
    required(re.search(r"free.{0,30}(?:activities|one-hour)|free, one-hour activities", text), "free activities")
    return {"cost": "free", "format": "online", "state": "ongoing"}


def uoi(page, item):
    text = page.text.lower()
    year = season(item)
    required(re.search(rf"сезону {year}", text), "season identity")
    match = required(re.search(rf"реєстрацію на [iі] етап завершено (\d{{1,2}}) ({MONTH}) (20\d\d)", text), "closed season deadline")
    return {"deadline": convert(*match.groups()), "state": "closed"}


def bober(page, item):
    text = page.text.lower()
    year = season(item)
    match = required(re.search(rf"бобер{DASH}{year}.{{0,220}}?(\d{{1,2}})\s*{DASH}\s*(\d{{1,2}}) ({MONTH}) {year}", text), "contest dates")
    start, end, month = match.groups()
    return {"start": convert(start, month, year), "end": convert(end, month, year)}


EN_MONTH_NAMES = r"(January|February|March|April|May|June|July|August|September|October|November|December)"


def waterloo(page, item):
    english_date = rf"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),? {EN_MONTH_NAMES} (\d{{1,2}}),? (20\d{{2}})"
    block = required(re.search(r"Important dates\s+(.*?)\s+Contest overview", page.text, re.I), "contest date section")[1]
    event = required(re.search(r"Outside North and South America:\s*(.*?)\s*Ordering deadline:", block, re.I), "international dates")[1]
    order = block.split("Ordering deadline:", 1)[1]
    if "/pcf" in item["url"]:
        order = required(re.search(r"outside of Canada and India\s*[-–—]\s*(.*)", order, re.I), "international deadline")[1]
    if "/ctmc" in item["url"]:
        order = required(re.search(r"In-school event:\s*(.*)", order, re.I), "school deadline")[1]

    def dates(text):
        return [datetime.strptime(f"{m[1]} {m[2]} {m[3]}", "%B %d %Y").date().isoformat()
                for m in re.finditer(english_date, text, re.I)]
    window = required(dates(event) or None, "contest window")
    deadline = required(dates(order) or None, "order deadline")[0]
    if deadline[:4] != str(season(item)) or deadline > window[0]:
        raise Review("source switched seasons or supplied invalid dates")
    result = {"start": window[0], "deadline": deadline}
    if len(window) > 1:
        result["end"] = window[-1]
    return result


def happy_paw(page, item):
    year = season(item)
    text = page.text.lower()
    if "гуманне ставлення до тварин" not in text:
        raise Review("competition not found")
    deadline = required(re.search(rf"подати заявку на участь до (\d{{1,2}}) ({MONTH}) ({year}) року", text), "application deadline")
    grades = required(re.search(r"учні (\d{1,2})\s*[-–—]\s*(\d{1,2}) класів", text), "eligibility")
    form = required(next((url for url, label in page.links
                          if url == label and urlsplit(url).hostname == "forms.gle"), None), "official form")
    return {"deadline": convert(*deadline.groups()), "grades": list(map(int, grades.groups())), "registration": form}


def special_maths(page, item):
    en = rf"{EN_MONTH_NAMES} (\d{{1,2}}),? (20\d{{2}})"
    deadline = required(re.search(rf"Free registration closes {en}", page.text, re.I), "free registration deadline")
    qualifier = required(re.search(rf"first round will take place online on {en}", page.text, re.I), "qualifying round")
    year = str(season(item))
    if deadline[3] != year or qualifier[3] != year:
        raise Review("source switched seasons")
    registration = required(next((url for url, label in page.links
                                  if urlsplit(url).hostname == "exam.specialmathscontest.com" and "register" in label.lower()), None), "official portal")
    dates = [datetime.strptime(" ".join(match.groups()), "%B %d %Y").date().isoformat() for match in (deadline, qualifier)]
    return {"deadline": dates[0], "start": dates[1], "registration": registration}


KNU_SUBJECTS = {"math": "математики", "it": "інформаційних технологій", "coding": "програмування"}


def knu_calendar(page, item):
    year = season(item)
    subject = KNU_SUBJECTS[item["id"].split("-")[1]]
    hit = re.search(rf"Олімпіада з {subject} для школярів та абітурієнтів\s*\([^)]+\)\.\s*(\d{{2}})\.(\d{{2}})", page.text)
    if not hit or str(year) not in page.text:
        raise Review("university calendar date not found")
    day, month = (int(n) for n in hit.groups())
    event = date(year, month, day).isoformat()
    return {"start": event, "end": event}


def oa_english(page, item):
    year = str(season(item))
    hit = re.search(rf"Заявка на участь у Олімпіаді[^.?!]{{0,130}}?\bз (\d{{1,2}}) ({MONTH}) (20\d{{2}}) року до (\d{{1,2}}) ({MONTH}) (20\d{{2}}) року", page.text, re.I)
    if not hit or hit[6] != year:
        raise Review("competition enrollment period not found")
    return {"opens": convert(*hit.groups()[:3]), "deadline": convert(*hit.groups()[3:])}


def ecosoft(page, item):
    year = str(season(item))
    hit = re.search(rf"відбірковий, триває з (\d{{1,2}})\s+({MONTH})\s+(20\d{{2}}) року до (\d{{1,2}})\s+({MONTH})\s+(20\d{{2}})", page.text, re.I)
    if not hit or hit[6] != year:
        raise Review("Ecosoft application dates not found")
    return {"opens": convert(*hit.groups()[:3]), "deadline": convert(*hit.groups()[3:])}


def course_page(page, item):
    """Generic check that a curated course page is still live."""
    if not page.text or re.search(r"^(?:access denied|just a moment|not found|404)", page.text, re.I):
        raise Review("course page did not return content")
    if not page.heading and item["title"].casefold() not in page.text.casefold() and len(page.text) < 400:
        raise Review("course heading not found")
    return {}


REFRESHERS = {fn.__name__: fn for fn in (man, nenc, nss, prometheus, olimpis, code, uoi, bober, waterloo, happy_paw,
                                         special_maths, knu_calendar, oa_english, ecosoft, course_page)}
# Refreshers that read a PDF linked from the record page rather than the page itself.
PDF_LINKS = {"nenc": lambda item: rf"krok_do_znan{season(item)}\.pdf$"}

__all__ = ["REFRESHERS", "PDF_LINKS", "Review", "Page"]
