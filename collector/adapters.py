"""Explicit extractors for each monitored official source."""
from datetime import date, datetime
from urllib.parse import urlsplit
import re

MONTHS = {name: i for i, name in enumerate(
    "січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня".split(), 1)}
MONTH = "|".join(MONTHS)
DASH = "[-–—−]"


class Review(ValueError):
    pass


def required(match, field):
    if match is None:
        raise Review(f"missing expected evidence: {field}")
    return match


def convert(day, month, year):
    return date(int(year), MONTHS[month.lower()], int(day)).isoformat()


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
    required(re.search(r"2026\s*/\s*2027", text), "season identity")
    deadline = required(re.search(rf"до (\d(?:\s*\d)?) ({MONTH}) (2\s*0\s*\d\s*\d) року зареєструватись", text), "registration deadline")
    age = required(re.search(r"віком від (\d+) до (\d+) років", text), "age range")
    grades = required(re.search(rf"\(\s*(\d+)\s*{DASH}\s*(\d+)\s*класи", text), "grades")
    day, month, year = deadline.groups()
    return {"deadline": convert(day.replace(" ", ""), month, year.replace(" ", "")), "age": list(map(int, age.groups())),
            "grades": list(map(int, grades.groups())), "format": "online"}


def nss(page, item):
    text = page.text.lower()
    season = item["id"].rsplit("-", 1)[-1]
    required(re.search(rf"isdc {season}\b", text), "season anchor")
    required(re.search(r"open each december.{0,90}deadline of february 15", text), "annual dates")
    required(re.search(r"up to 12th grade", text), "grade limit")
    return {"deadline": date(int(season), 2, 15).isoformat(), "grades": [1, 12]}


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
    year = item["id"].rsplit("-", 1)[-1]
    m = required(re.search(rf"олімпіс {year}\s*{DASH}\s*весняна сесія\s*:?.{{0,150}}?з (\d{{1,2}}) до (\d{{1,2}}) ({MONTH}) {year} р", text), "spring dates")
    start, end, month = m.groups()
    required(re.search(rf"реєстрація учнів відбувається до закінчення конкурсів\s*{DASH}\s*{end} {month}", text), "registration deadline")
    return {"start": convert(start, month, year), "end": convert(end, month, year), "deadline": convert(end, month, year)}


def code(page, item):
    del item
    text = page.text.lower()
    required(re.search(r"hour of ai", text), "program identity")
    required(re.search(r"free.{0,30}(?:activities|one-hour)|free, one-hour activities", text), "free activities")
    return {"cost": "free", "format": "online", "state": "ongoing"}


def uoi(page, item):
    text = page.text.lower()
    year = item["id"].rsplit("-", 1)[-1]
    required(re.search(rf"сезону {year}", text), "season identity")
    match = required(re.search(rf"реєстрацію на [iі] етап завершено (\d{{1,2}}) ({MONTH}) (20\d\d)", text), "closed season deadline")
    return {"deadline": convert(*match.groups()), "state": "closed"}


def bober(page, item):
    text = page.text.lower()
    year = item["id"].rsplit("-", 1)[-1]
    match = required(re.search(rf"бобер{DASH}{year}.{{0,220}}?(\d{{1,2}})\s*{DASH}\s*(\d{{1,2}}) ({MONTH}) {year}", text), "contest dates")
    start, end, month = match.groups()
    return {"start": convert(start, month, year), "end": convert(end, month, year)}


def waterloo(page, item):
    month = r"(January|February|March|April|May|June|July|August|September|October|November|December)"
    english_date = rf"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),? {month} (\d{{1,2}}),? (20\d{{2}})"
    block = required(re.search(r"Important dates\s+(.*?)\s+Contest overview", page.text, re.I), "contest date section")[1]
    # These are the contest and order dates relevant to Ukrainian schools.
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
    if deadline[:4] != item["id"].rsplit("-", 1)[-1] or deadline > window[0]:
        raise Review("source switched seasons or supplied invalid dates")
    result = {"start": window[0], "deadline": deadline}
    if len(window) > 1:
        result["end"] = window[-1]
    return result


def happy_paw(page, item):
    year = item["id"].rsplit("-", 1)[-1]
    text = page.text.lower()
    if "гуманне ставлення до тварин" not in text:
        raise Review("competition not found")
    deadline = required(re.search(rf"подати заявку на участь до (\d{{1,2}}) ({MONTH}) ({year}) року", text), "application deadline")
    grades = required(re.search(r"учні (\d{1,2})\s*[-–—]\s*(\d{1,2}) класів", text), "eligibility")
    form = required(next((url for url, label in page.links
                          if url == label and urlsplit(url).hostname == "forms.gle"), None), "official form")
    return {"deadline": convert(*deadline.groups()), "grades": list(map(int, grades.groups())), "registration": form}


def special_maths(page, item):
    text = page.text
    month = r"(January|February|March|April|May|June|July|August|September|October|November|December)"
    en_date = rf"{month} (\d{{1,2}}),? (20\d{{2}})"
    deadline = required(re.search(rf"Free registration closes {en_date}", text, re.I), "free registration deadline")
    qualifier = required(re.search(rf"first round will take place online on {en_date}", text, re.I), "qualifying round")
    season = item["id"].rsplit("-", 1)[-1]
    if deadline[3] != season or qualifier[3] != season:
        raise Review("source switched seasons")
    registration = required(next((url for url, label in page.links
                                  if urlsplit(url).hostname == "exam.specialmathscontest.com" and "register" in label.lower()), None), "official portal")
    dates = [datetime.strptime(" ".join(match.groups()), "%B %d %Y").date().isoformat() for match in (deadline, qualifier)]
    return {"deadline": dates[0], "start": dates[1], "registration": registration}


ADAPTERS = {fn.__name__: fn for fn in (man, nenc, nss, prometheus, olimpis, code, uoi, bober, waterloo, happy_paw, special_maths)}


def discover_man(page):
    """Find links for review. Snapshot items require evidence and editorial approval."""
    seen = set()
    for url, label in page.links:
        parts = urlsplit(url)
        if parts.hostname != "man.gov.ua" or not parts.path.startswith("/contests/") or not label:
            continue
        clean = parts._replace(query="", fragment="").geturl()
        if clean not in seen:
            seen.add(clean)
            yield {"url": clean, "title": label[:180], "source": "man", "status": "pending_review"}
