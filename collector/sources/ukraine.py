"""Ukrainian olympiad platforms and official competition indexes."""
from datetime import date
import logging
import re
from urllib.parse import urlsplit

from . import base, make_record_id, plugin
from ..extract import IGNORE, SUBJECT, analyze
from ..text import MONTH, clean_url, convert, space, topics_for


def subject_variants(choices):
    """[(subject, [grades])] -> variants list and the union of grades."""
    variants, union = [], set()
    for subject, grades in choices:
        variant = {"label": subject}
        if grades:
            variant["grades"] = [min(grades), max(grades)]
            union.update(grades)
        variants.append(variant)
    return variants, sorted(union)


@plugin("naurok")
def naurok(ctx, source, options):
    page = ctx.fetch.get(source["url"])
    season = re.search(r"^([IVXLCDM]+).*\((Осінь|Зима|Весна|Літо) (20\d{2})\)", page.heading)
    dates = re.search(r"Реєстрація\s+(\d{2})\.(\d{2})\s*[–—-]\s*(\d{2})\.(\d{2}).{0,35}?Олімпіада\s+(\d{2})\.(\d{2})\s*[–—-]\s*(\d{2})\.(\d{2})", page.text)
    section = re.search(r"Перелік олімпіад\s+(.*?)\s+Для вчителя", page.text)
    if not season or not dates or not section:
        raise ValueError("session heading, dates or subjects missing")
    number, period, year = season.groups()
    values = [int(n) for n in dates.groups()]
    opens, deadline, start, end = [date(int(year), values[i + 1], values[i]).isoformat() for i in (0, 2, 4, 6)]
    if opens > deadline or start > end:
        raise ValueError("session crosses calendar years")
    found = re.findall(r"(.+?)\s+(\d{1,2}(?:\s*[–—,-]\s*\d{1,2})?)\s+клас(?=\s|$)", section[1])
    if len(found) < 5:
        raise ValueError("subject list changed")
    choices = []
    for subject, grades in found:
        bounds = [int(n) for n in re.findall(r"\d+", grades)]
        span = bounds if "," in grades else list(range(min(bounds), max(bounds) + 1))
        choices.append((subject.strip(), [g for g in span if 1 <= g <= 12]))
    variants, grades = subject_variants(choices)
    student = next((link for link, label in page.links if urlsplit(link).hostname == "naurok.ua"
                    and urlsplit(link).path == "/reg" and "як учень" in label.lower()), None)
    record = base(source, page.url, ctx, f"naurok-{year}-{number.lower()}", type="olympiad",
                  title=f"{number} Всеукраїнська інтернет-олімпіада «На Урок», {period.lower()} {year}",
                  description=f"Онлайн-олімпіади з {len(variants)} предметів для учнів {grades[0]}–{grades[-1]} класів. Обери свій предмет і клас.",
                  tags=sorted({t for subject, _ in choices for t in topics_for(subject)}), scope="national",
                  format="online", opens=opens, deadline=deadline, start=start, end=end, gradeOptions=grades,
                  variants=variants, series="Олімпіади «На Урок»", language="Українська", audience="school")
    if "Участь безкоштовна" in page.text:
        record["cost"] = "free"
    if student:
        record.update(registration=student, applicationMode="either",
                      applicationSteps=["На сайті «На Урок» створи обліковий запис учня або увійди.",
                                        "Обери предмет. Якщо тебе вже зареєструвала школа, використай пароль від учителя."])
    return [record], []


@plugin("vseosvita")
def vseosvita(ctx, source, options):
    index = ctx.fetch.get(source["url"])
    editions = {}
    for url, label in index.links:
        match = re.fullmatch(r"/olympiad/s(\d+)(?:/index)?/?", urlsplit(url).path)
        if urlsplit(url).hostname == "vseosvita.ua" and match and "олімпіад" in label.lower():
            editions[int(match[1])] = clean_url(url)
    if not editions and not source.get("featured"):
        raise ValueError("no olympiad edition linked from the index")
    page = ctx.fetch.get(editions[max(editions)] if editions else source["featured"])
    season = re.search(r"(Зима|Осінь|Весна)\s*[—–-]\s*(20\d{2})/(20\d{2})", page.text)
    window = re.search(rf"Проходження олімпіади:\s*з (\d{{1,2}}) ({MONTH}) по (\d{{1,2}}) ({MONTH})", page.text)
    subjects = re.search(r"Обирай свою олімпіаду\s*\(\d+\)\s+(.*?)\s+Переваги олімпіад", page.text)
    office = next((url for url, label in page.links if label == "Кабінет олімпіади" and urlsplit(url).hostname == "vseosvita.ua"), None)
    if not all((season, window, subjects, office)):
        raise ValueError("season, subjects or registration cabinet missing")
    first, second = int(season[2]), int(season[3])
    start = convert(window[1], window[2], first if window[2] in {"вересня", "жовтня", "листопада", "грудня"} else second)
    end = convert(window[3], window[4], second if window[4] not in {"вересня", "жовтня", "листопада"} else first)
    listing = re.sub(r"Дошкілля дошкільнята\s*\d+\s*[—–-]\s*\d+\s*років|Завжди безплатно", "", subjects[1])
    found = re.findall(r"([А-ЯІЇЄҐа-яіїєґ’ʼ' -]+?)\s+(\d{1,2})\s*[—–-]\s*(\d{1,2})\s*класи", listing)
    if len(found) < 10:
        raise ValueError("subject list changed")
    choices = [(subject.strip(), list(range(int(lo), int(hi) + 1))) for subject, lo, hi in found]
    variants, grades = subject_variants(choices)
    fee = re.search(r"внесок за одного учасника однієї олімпіади становить\s*(\d+)\s*грн", page.text, re.I)
    record = base(source, page.url, ctx, f"vseosvita-{ {'Зима': 'winter', 'Осінь': 'autumn', 'Весна': 'spring'}[season[1]]}-{second}", type="olympiad",
                  title=f"{season[1]}ова олімпіада «Всеосвіта» {first}/{second}" if season[1] == "Зима" else f"Олімпіада «Всеосвіта», {season[1].lower()} {first}/{second}",
                  description=f"Дистанційні предметні олімпіади з {len(variants)} предметів. Учасників реєструє вчитель у кабінеті олімпіади.",
                  tags=sorted({t for subject, _ in choices for t in topics_for(subject)}), scope="national", format="online",
                  start=start, end=end, state="open" if start <= ctx.today <= end else "upcoming", gradeOptions=grades,
                  variants=variants, registration=office, applicationMode="school", series="Олімпіади «Всеосвіта»",
                  language="Українська", audience="school",
                  applicationSteps=["Попроси вчителя додати тебе й обрати предмет у кабінеті олімпіади.",
                                    "Отримай від учителя код доступу і відкрий завдання в кабінеті учня."])
    if fee:
        record.update(cost="paid", price=f"{fee[1]} грн за предмет; українська мова — безкоштовно" if re.search(r"української мови БЕЗПЛАТНА", page.text, re.I) else f"{fee[1]} грн за предмет")
    return [record], []


@plugin("ilearn")
def ilearn(ctx, source, options):
    about = ctx.fetch.get("https://ilearn.org.ua/page/about")
    free = bool(re.search(r"без(?:платна|коштовна|оплатна) освітня онлайн.платформа", about.text, re.I))
    page = ctx.fetch.get(source["url"])
    today = date.fromisoformat(ctx.today)
    rows = []
    for url, label in page.links:
        if urlsplit(url).hostname != "ilearn.org.ua":
            continue
        match = re.fullmatch(r"(.+?) Пн Вт Ср Чт Пт Сб Нд Найближчий (\d{2})\.(\d{2}) о (\d{2}:\d{2})", label)
        if not match:
            continue
        subject, day, month, time = match.groups()
        try:
            start = date(today.year, int(month), int(day))
            if today.month == 12 and start.month == 1:
                start = start.replace(year=today.year + 1)
        except ValueError:
            continue
        if not 0 <= (start - today).days <= 14:
            continue
        rows.append(base(source, url, ctx, make_record_id("ilearn", subject, start), type="webinar",
                         title=f"{subject}: вебінар iLearn", description=f"Підготовка до НМТ наживо з викладачем. Початок о {time} за розкладом iLearn.",
                         tags=topics_for(subject), scope="national", language="Українська", format="online",
                         cost="free" if free else None, state="upcoming", start=start.isoformat(), end=start.isoformat(),
                         audience="school", grades=[10, 11], series="Вебінари iLearn"))
    if not rows:
        raise ValueError("no upcoming iLearn webinars in the public schedule")
    return rows, []


@plugin("olympiad-index")
def olympiad_index(ctx, source, options):
    """Follow competition links from an official index page and read each announcement."""
    index = ctx.fetch.get(source.get("index", source["url"]))
    domain = (urlsplit(index.url).hostname or "").removeprefix("www.")
    links = {}
    for url, label in index.links:
        parts = urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").removeprefix("www.") != domain or parts.fragment:
            continue
        label = space(label)
        if not label or len(label) > 250 or not SUBJECT.search(label) or IGNORE.search(label):
            continue
        clean = url.rstrip("/")
        if clean in ctx.known or clean == index.url.rstrip("/") or parts.path in {"", "/"}:
            continue
        links.setdefault(url, label)
    return follow(ctx, source, links, options.get("limit", 10))


def follow(ctx, source, links, limit):
    rows, pending = [], []
    for position, (url, label) in enumerate(links.items()):
        if position >= limit:
            pending.append({"url": url, "title": label, "source": source["id"], "status": "pending_review"})
            continue
        try:
            record = analyze(ctx, source, ctx.fetch.get(url), label)
        except (OSError, ValueError) as exc:
            logging.info("%s article %s: %s", source["id"], urlsplit(url).path, exc)
            record = None
        if record:
            rows.append(record)
        else:
            pending.append({"url": url, "title": label, "source": source["id"], "status": "pending_review"})
    return rows, pending
