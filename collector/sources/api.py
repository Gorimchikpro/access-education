"""Collectors for platforms with public JSON APIs or embedded event data."""
from datetime import date, datetime, timezone
import json
import logging
import re
from html import unescape
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import Skip, base, plugin
from ..text import en_date, iso_day, space, topics_for

KYIV = ZoneInfo("Europe/Kyiv")


def kyiv(moment):
    return moment.astimezone(KYIV)


def hours(seconds):
    value = seconds / 3600
    return f"{value:g} год"


# ---------------------------------------------------------------- programming contests

@plugin("codeforces")
def codeforces(ctx, source, options):
    payload = ctx.fetch.get_json("https://codeforces.com/api/contest.list?gym=false")
    if payload.get("status") != "OK":
        raise ValueError("Codeforces API returned an error")
    return parse_codeforces(payload["result"], source, ctx), []


def parse_codeforces(contests, source, ctx):
    rows = []
    for c in contests:
        if c.get("phase") != "BEFORE" or not c.get("startTimeSeconds"):
            continue
        start = kyiv(datetime.fromtimestamp(c["startTimeSeconds"], timezone.utc))
        name = space(c["name"])
        division = re.search(r"Div\.\s*(\d)", name)
        level = {"1": "Просунутий", "2": "Середній", "3": "Початковий", "4": "Початковий"}.get(division[1] if division else "", "")
        url = f"https://codeforces.com/contests/{c['id']}"
        rows.append(base(source, url, ctx, f"codeforces-{c['id']}", title=name, type="contest",
                         description=f"Онлайн-раунд з алгоритмічного програмування на Codeforces. Тривалість {hours(c.get('durationSeconds', 7200))}.",
                         tags=["Програмування", "Інформатика"], scope="global", format="online", cost="free",
                         state="upcoming", start=start.date().isoformat(), end=start.date().isoformat(),
                         registration=url, applicationMode="individual", language="Англійська",
                         level=level or None, series="Codeforces",
                         eligibility=f"Початок о {start:%H:%M} за київським часом. Реєстрація відкривається на сторінці раунду."))
    return rows


@plugin("codechef")
def codechef(ctx, source, options):
    payload = ctx.fetch.get_json("https://www.codechef.com/api/list/contests/all")
    rows = []
    for c in payload.get("future_contests", []) + payload.get("present_contests", []):
        code, name = c.get("contest_code"), space(c.get("contest_name", ""))
        try:
            start = kyiv(datetime.fromisoformat(c["contest_start_date_iso"]))
            end = kyiv(datetime.fromisoformat(c["contest_end_date_iso"]))
        except (KeyError, ValueError):
            continue
        if not code or not name or end.date().isoformat() < ctx.today:
            continue
        url = f"https://www.codechef.com/{code}"
        rows.append(base(source, url, ctx, f"codechef-{code.lower()}", title="CodeChef " + name if "codechef" not in name.lower() else name,
                         type="contest", description="Онлайн-змагання з програмування на CodeChef для учасників будь-якого рівня.",
                         tags=["Програмування", "Інформатика"], scope="global", format="online", cost="free",
                         state="upcoming" if start.date().isoformat() > ctx.today else "open",
                         start=start.date().isoformat(), end=end.date().isoformat(), registration=url,
                         applicationMode="individual", language="Англійська", series="CodeChef",
                         eligibility=f"Початок о {start:%H:%M} за київським часом."))
    return rows[:12], []


@plugin("atcoder")
def atcoder(ctx, source, options):
    page = ctx.fetch.get("https://atcoder.jp/contests/")
    schedule = page.text.split("Recent Contests", 1)[0]
    rows = {}
    for url, label in page.links:
        parts = urlsplit(url)
        match = re.fullmatch(r"/contests/(abc|arc)(\d+)", parts.path)
        if parts.hostname != "atcoder.jp" or not match or not re.search(r"(Beginner|Regular) Contest", label):
            continue
        title = ("AtCoder Beginner Contest " if match[1] == "abc" else "AtCoder Regular Contest ") + match[2]
        if title not in schedule or match[0] in rows:
            continue
        try:
            contest = ctx.fetch.get(url)
        except (OSError, ValueError) as exc:
            logging.warning("AtCoder %s: %s", match[0], exc)
            continue
        when = re.search(r"Contest Duration:\s*(20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}[+-]\d{4})", contest.text)
        if not when:
            continue
        moment = kyiv(datetime.strptime(when[1], "%Y-%m-%d %H:%M:%S%z"))
        day = moment.date().isoformat()
        if day < ctx.today:
            continue
        rows[match[0]] = base(source, url, ctx, "atcoder-" + match[1] + match[2], title=title, type="contest",
                              description="Відкритий онлайн-раунд з алгоритмічного програмування від AtCoder.",
                              tags=["Програмування", "Інформатика"], scope="global", format="online", cost="free",
                              state="upcoming", start=day, end=day, registration=url, applicationMode="individual",
                              language="Англійська", series="AtCoder", level="Початковий" if match[1] == "abc" else "Середній",
                              eligibility=f"Початок о {moment:%H:%M} за київським часом.",
                              applicationSteps=["Увійди до AtCoder або створи обліковий запис.", "Відкрий сторінку раунду та натисни Register."])
        if len(rows) >= 5:
            break
    if not rows:
        raise ValueError("no upcoming AtCoder contests found")
    return list(rows.values()), []


# ---------------------------------------------------------------- hackathons

DEVPOST_RANGE = re.compile(r"^(\w{3}) (\d{1,2})(?:, (\d{4}))? - (?:(\w{3}) )?(\d{1,2}), (\d{4})$")


def devpost_dates(text):
    match = DEVPOST_RANGE.match(space(text))
    if not match:
        return None, None
    m1, d1, y1, m2, d2, y2 = match.groups()
    m2 = m2 or m1
    end = en_date(m2, d2, y2)
    start_year = y1 or (y2 if en_date(m1, 1, 2000) <= en_date(m2, 1, 2000) else str(int(y2) - 1))
    return en_date(m1, d1, start_year), end


# Class projects and internal company events are listed publicly but are not open to outsiders.
DEVPOST_CLASSWORK = re.compile(r"senior design|capstone|\bclass of\b|\bcourse\b|\bsemester\b|\bhomework\b|(?-i:\b[A-Z]{2,4}[ -]?(?!20\d\d)\d{3,4}[A-Z]?\b)|internal|employees only", re.I)


DEVPOST_TEENS = re.compile(r"high ?school|\bteens?\b|\byouth\b|middle school|k-12|secondary school|\bhs\b|under 18|ages? 1[3-7]", re.I)
UKRAINE = re.compile(r"ukrain|україн|kyiv|київ|kiev|lviv|львів|kharkiv|харків|odesa|одеса|dnipro|дніпро", re.I)
DEVPOST_ELIGIBILITY = {
    "adult": "Devpost зазвичай допускає лише повнолітніх (18+), а деякі хакатони обмежують країни участі. "
             "Перевір блок «Who can participate» на сторінці хакатону.",
    "school": "Хакатон для школярів. Вікові умови й країни участі перевір у блоці «Who can participate» на сторінці хакатону.",
}
DEVPOST_THEMES = {
    "Machine Learning/AI": "штучний інтелект", "Beginner Friendly": "для початківців", "Web": "веброзробка",
    "Mobile": "мобільні застосунки", "Gaming": "ігри", "Education": "освіта", "Social Good": "соціальні проєкти",
    "Health": "здоров’я", "Fintech": "фінтех", "Blockchain": "блокчейн", "Cybersecurity": "кібербезпека",
    "Design": "дизайн", "Productivity": "продуктивність", "Enterprise": "рішення для бізнесу", "Open Ended": "вільна тема",
    "IoT": "інтернет речей", "AR/VR": "AR/VR", "Low/No Code": "no-code", "Databases": "бази даних", "DevOps": "DevOps",
    "Communication": "комунікації", "Lifehacks": "лайфхаки", "Music/Art": "музика й мистецтво", "Quantum": "квантові обчислення",
    "Robotic Process Automation": "автоматизація", "Voice skills": "голосові асистенти", "E-commerce/Retail": "електронна комерція",
    "Government": "держсервіси", "Hardware": "апаратні проєкти", "Space": "космос", "Sustainability": "сталий розвиток",
    "Environment": "екологія", "Science": "наука", "Animals": "тварини", "Graphics": "графіка", "Video": "відео",
}


def devpost_summary(online, audience, themes, prize, registrations):
    kind = "Онлайн-хакатон" if online else "Хакатон"
    who = " для школярів" if audience == "school" else " для повнолітніх учасників"
    text = kind + who
    topics = [DEVPOST_THEMES[t] for t in themes if t in DEVPOST_THEMES][:4]
    if topics:
        text += ". Теми: " + ", ".join(topics)
    text += "."
    if prize and re.search(r"[1-9]", prize):
        text += f" Призовий фонд {prize}."
    if registrations and int(registrations) >= 20:
        text += f" Зареєструвалося {int(registrations)} учасників."
    return text


def organizer_name(value):
    name = space(value or "")
    if not name or name != name.lower():
        return name
    small = {"of", "and", "the", "for", "at", "in", "de"}
    return " ".join(w if i and w in small else w[:1].upper() + w[1:] for i, w in enumerate(name.split()))


@plugin("devpost")
def devpost(ctx, source, options):
    rows, page = [], 1
    while page <= options.get("pages", 25):
        payload = ctx.fetch.get_json(f"https://devpost.com/api/hackathons?status[]=upcoming&status[]=open&page={page}")
        batch = payload.get("hackathons", [])
        rows.extend(parse_devpost(batch, source, ctx))
        if not batch or page * payload.get("meta", {}).get("per_page", 9) >= payload.get("meta", {}).get("total_count", 0):
            break
        page += 1
    return rows, []


def parse_devpost(items, source, ctx):
    rows = []
    for h in items:
        url, title = h.get("url"), space(unescape(h.get("title", "")))
        if not url or not title or h.get("invite_only") or h.get("open_state") not in {"open", "upcoming"}:
            continue
        if DEVPOST_CLASSWORK.search(title):
            continue
        start, end = devpost_dates(h.get("submission_period_dates", ""))
        if not end or end < ctx.today:
            continue
        place = (h.get("displayed_location") or {}).get("location") or ""
        online = place.lower() == "online"
        if not online and not UKRAINE.search(place):
            continue  # in-person events abroad are out of reach for the catalog's readers
        themes = [t["name"] for t in h.get("themes", []) if t.get("name")]
        prize = space(re.sub(r"<[^>]+>", "", unescape(h.get("prize_amount") or "")))
        # Devpost pages, where age and country rules are listed, refuse automated readers, and
        # Devpost's standard rules admit only participants above the age of majority. Unless the
        # title says the event is for teenagers, treat it as 18+.
        audience = "school" if DEVPOST_TEENS.search(title) else "adult"
        image = h.get("thumbnail_url") or ""
        if image.startswith("//"):
            image = "https:" + image
        row = base(source, url, ctx, f"devpost-{h['id']}", title=title, type="hackathon",
                   organizer=organizer_name(h.get("organization_name")) or "Devpost",
                   description=devpost_summary(online, audience, themes, prize, h.get("registrations_count")),
                   tags=topics_for(title, " ".join(themes)) or ["Програмування"],
                   scope="global", format="online" if online else "offline", cost="free", audience=audience,
                   state="open" if h.get("open_state") == "open" else "upcoming",
                   deadline=end, registration=url, language="Англійська",
                   eligibility=DEVPOST_ELIGIBILITY[audience])
        if start and start <= end:
            row["opens"] = start
        if not online and place:
            row["location"] = place
        if prize and re.search(r"\d", prize) and not re.fullmatch(r"\D*0+\D*", prize):
            row["prize"] = prize
        if image.startswith("https://"):
            row["image"] = image
        if h.get("registrations_count"):
            row["participants"] = int(h["registrations_count"])
        rows.append(row)
    return rows


def mlh_season(today):
    year, month = int(today[:4]), int(today[5:7])
    return year + 1 if month >= 7 else year


def embedded_objects(text, marker):
    """Decode JSON embedded in a page at each `marker` and yield every nested object."""
    decoder = json.JSONDecoder()
    position = text.find(marker)
    while position != -1:
        try:
            value, end = decoder.raw_decode(text, position)
        except ValueError:
            position = text.find(marker, position + 1)
            continue
        stack = [value]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                yield item
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
        position = text.find(marker, end)


@plugin("mlh")
def mlh(ctx, source, options):
    season = mlh_season(ctx.today)
    page = ctx.fetch.get(f"https://mlh.io/seasons/{season}/events", source_html=True)
    rows = parse_mlh(page.text, source, ctx)
    if not rows and '"startsAt"' not in page.text:
        # No rows is fine when every event is in person abroad; no event data at all means the page changed.
        raise ValueError("no MLH events found in page data")
    return rows, []


def parse_mlh(text, source, ctx):
    rows, seen = [], set()
    for event in embedded_objects(text, '{"id":"'):
        if not isinstance(event, dict) or "startsAt" not in event or not event.get("name") or event.get("slug") in seen:
            continue
        seen.add(event.get("slug"))
        start, end = iso_day(event.get("startsAt")), iso_day(event.get("endsAt"))
        if not start or not end or end < ctx.today:
            continue
        link = event.get("websiteUrl") or ("https://mlh.io" + event["url"] if str(event.get("url", "")).startswith("/") else "")
        if not link.startswith("https://"):
            continue
        fmt = {"physical": "offline", "virtual": "online", "digital": "online", "hybrid": "hybrid"}.get(event.get("formatType"), "offline")
        venue = event.get("venueAddress") or {}
        location = space(event.get("location") or ", ".join(v for v in (venue.get("city"), venue.get("country")) if v))
        if fmt == "offline" and not UKRAINE.search(location):
            continue  # in-person student hackathons abroad are out of reach for the catalog's readers
        image = event.get("backgroundUrl") or event.get("logoUrl") or ""
        row = base(source, link, ctx, "mlh-" + re.sub(r"[^a-z0-9-]", "", event.get("slug", "").lower())[:60],
                   title=space(event["name"]), type="hackathon", organizer="Major League Hacking",
                   description={"online": "Онлайн-хакатон", "hybrid": "Гібридний хакатон"}.get(fmt, "Хакатон") + " для студентів з мережі Major League Hacking.",
                   eligibility="Хакатони MLH розраховані на студентів; більшість приймає учасників від 18 років. Умови вказані на сторінці події.",
                   tags=topics_for(event["name"], " ".join((event.get("customFields") or {}).get("hackathon_focus") or [])) or ["Програмування"],
                   scope="global", format=fmt, cost="free", audience="student", state="upcoming" if start > ctx.today else "open",
                   start=start, end=end, registration=link, language="Англійська", series="MLH")
        if fmt != "online" and location:
            row["location"] = location
        if image.startswith("https://"):
            row["image"] = image
        rows.append(row)
    return rows


@plugin("hackclub")
def hackclub(ctx, source, options):
    payload = ctx.fetch.get_json("https://hackclub.com/api/v1/events?status=upcoming,ongoing&limit=100")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("unexpected Hack Club Events API response")
    rows = []
    for event in payload["data"]:
        url, name, external = (event.get(k) for k in ("url", "name", "id"))
        if not all(isinstance(v, str) and v.strip() for v in (url, name, external)) or not url.startswith("https://"):
            continue
        start, end = iso_day(event.get("startDate")), iso_day(event.get("endDate"))
        if not start or not end or end < ctx.today or end < start:
            continue
        info = space(event.get("description") or "")
        fmt = {"online": "online", "both": "hybrid", "in-person": "offline"}.get(event.get("format") or "online", "online")
        hackathon = bool(re.search(r"hackathon|game jam|\bjam\b", f"{name} {info}", re.I))
        rows.append(base(source, url, ctx, "hack-club-" + external.lower(), title=space(name) + " (Hack Club)",
                         type="hackathon" if hackathon else "program",
                         description=info[:240] if len(info) > 30 else "Практична програма Hack Club для підлітків: створи власний проєкт разом зі спільнотою.",
                         tags=topics_for(name, info) or ["Програмування"], scope="global", format=fmt, cost="free",
                         audience="school", language="Англійська", age=[13, 18], start=start, end=end,
                         state="upcoming" if start > ctx.today else "ongoing", series="Hack Club",
                         eligibility="Для підлітків 13–18 років з будь-якої країни. Умови участі вказані на сторінці програми."))
    return rows, []
