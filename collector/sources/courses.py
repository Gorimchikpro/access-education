"""Course catalogues: Open edX platforms, Diia.Education, Harvard CS50, the national online school."""
from collections import defaultdict
import logging
import re
import unicodedata
from urllib.parse import quote, urlsplit

from . import base, make_record_id, plugin
from ..text import clean_url, iso_day, shorten, space, topics_for, youtube_link

SCHOOL_WORDS = r"школяр|підлітк|старшоклас|абітурієнт|(?<!к)учнів|дитин|дітей"
CYRILLIC = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")


def course_video(page):
    links = [url for url, label in page.links if re.search(r"лекц|плейлист|lecture|playlist|вбудоване відео|^youtube$", label, re.I)]
    return next((link for url in links if (link := youtube_link(url))), None)


@plugin("openedx")
def openedx(ctx, source, options):
    """Every public, enrollable course from an Open edX LMS course API."""
    root = options["base"].rstrip("/")
    url, courses = f"{root}/api/courses/v1/courses/?page_size=100", []
    for _ in range(options.get("pages", 30)):
        payload = ctx.fetch.get_json(url)
        courses.extend(payload.get("results", []))
        url = (payload.get("pagination") or {}).get("next")
        if not url:
            break
    rows = parse_openedx(courses, source, ctx, root)
    if not rows:
        raise ValueError("course API returned no enrollable courses")
    return rows, []


def parse_openedx(courses, source, ctx, root):
    rows = []
    for c in courses:
        if c.get("hidden") or c.get("invitation_only") or not c.get("name") or not c.get("id"):
            continue
        end, enrollment_end = iso_day(c.get("end")), iso_day(c.get("enrollment_end"))
        if (end and end < ctx.today) or (enrollment_end and enrollment_end < ctx.today):
            continue
        start = iso_day(c.get("start"))
        name = space(c["name"])
        org = space(c.get("org") or "")
        organizer = source["name"]
        if org and len(org) > 4 and org.lower() not in source["name"].lower():
            organizer = f"{source['name']}, {org}"
        media = c.get("media") or {}
        image = ((media.get("image") or {}).get("large") or (media.get("course_image") or {}).get("uri_absolute")
                 or (media.get("banner_image") or {}).get("uri_absolute") or "")
        description = shorten(c.get("short_description") or "", 260) or f"Онлайн-курс на платформі {source['name']}."
        row = base(source, f"{root}/courses/{quote(c['id'], safe=':+')}/about", ctx,
                   make_record_id(source["id"], c["id"]), title=name, type="course", organizer=organizer,
                   description=description, tags=topics_for(name, description), scope="national", format="online",
                   language="Українська" if CYRILLIC.search(name) else "Англійська",
                   state="upcoming" if start and start > ctx.today else "ongoing", series=None)
        if source.get("freeCourses"):
            row["cost"] = "free"
            row["eligibility"] = "Навчальні матеріали безкоштовні. Умови отримання сертифіката вказані на сторінці курсу."
        if start and start > ctx.today:
            row["start"] = start
        if enrollment_end:
            row["deadline"] = enrollment_end
        if end:
            row["end"] = end
        if image.startswith("https://"):
            row["image"] = image
        rows.append(row)
    return rows


@plugin("diia")
def diia(ctx, source, options):
    return course_links(ctx, source, "diia"), []


@plugin("harvard")
def harvard(ctx, source, options):
    return course_links(ctx, source, "harvard"), []


def harvard_video(fetch, page):
    if link := course_video(page):
        return link
    course = urlsplit(page.url).path.split("/")[1]
    for url, _ in page.links:
        parts = urlsplit(url)
        if parts.hostname == "cs50.harvard.edu" and re.fullmatch(rf"/{re.escape(course)}/(?:20\d{{2}}/)?weeks/[01]/?", parts.path):
            try:
                return course_video(fetch.get(url))
            except (OSError, ValueError):
                return None
    return None


def course_links(ctx, source, provider):
    index = ctx.fetch.get(source.get("index", source["url"]))
    host = urlsplit(index.url).hostname
    eligible = {}
    for url, label in index.links:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname != host:
            continue
        if provider == "diia":
            if not re.fullmatch(r"/courses/[a-z0-9-]+/?", parts.path) or not re.search(SCHOOL_WORDS, label, re.I):
                continue
        elif not re.fullmatch(r"/(?:x|scratch|python|web|sql|ai|r|cybersecurity|technology|games|law|business)/?", parts.path) or not re.match(r"CS50", label):
            continue
        eligible[clean_url(url).rstrip("/")] = label
    if not eligible:
        raise ValueError("no supported course links on the index")
    rows = []
    for url, label in list(eligible.items())[:24]:
        try:
            page = ctx.fetch.get(url + "/" if provider == "harvard" else url)
        except (ValueError, OSError) as exc:
            logging.warning("%s course %s: %s", source["id"], urlsplit(url).path, exc)
            continue
        title = page.heading if provider == "diia" else label
        if not title or len(title) > 130:
            continue
        summary = space(page.description)
        if not summary or len(summary) > 240 or re.search(r"дія.освіта.*(?:платформа|безоплатна)", summary, re.I):
            summary = "Навчальний серіал на Дія.Освіта." if provider == "diia" else "Лекції, практичні завдання й проєкти Harvard CS50."
        tags = topics_for(title, summary) or (["Інформатика"] if provider == "harvard" else [])
        row = base(source, page.url, ctx, make_record_id(source["id"], page.url), title=title, description=summary,
                   type="course", tags=tags, scope="global" if provider == "harvard" else "national",
                   state="ongoing", format="online", language="Українська" if provider == "diia" else "Англійська",
                   audience="school" if provider == "diia" else "all")
        if provider == "harvard":
            if not re.search(r"open(course)?ware|for free|free certificate", page.text, re.I):
                continue
            if link := harvard_video(ctx.fetch, page):
                row["video"] = link
        if source.get("freeCourses") or provider == "harvard":
            row["cost"] = "free"
        if page.image.startswith("https://"):
            row["image"] = page.image
        rows.append(row)
    return rows


@plugin("school-courses")
def school_courses(ctx, source, options):
    """Grade-by-grade school subjects, grouped into one record per subject with grade variants."""
    index = ctx.fetch.get(source["url"])
    domain = urlsplit(index.url).hostname
    grades = {}
    for url, _ in index.links:
        parts = urlsplit(url)
        grade = re.fullmatch(r"/course_category/(\d{1,2})-klas/?", parts.path)
        if parts.scheme == "https" and parts.hostname == domain and grade and 1 <= int(grade[1]) <= 12:
            grades[int(grade[1])] = clean_url(url)
    if len(grades) < 6:
        raise ValueError("school grade pages not found")
    subjects = defaultdict(dict)
    for grade, url in sorted(grades.items()):
        try:
            page = ctx.fetch.get(url)
        except (OSError, ValueError) as exc:
            logging.warning("school catalogue grade %s: %s", grade, exc)
            continue
        for address, label in page.links:
            parts = urlsplit(address)
            if parts.scheme != "https" or parts.hostname != domain or not re.fullmatch(r"/courses/course-v1(?::|%3A)[^/]+/about/?", parts.path, re.I):
                continue
            title = re.sub(r"^Д[ІI]ЗНАТИСЯ Б[ІI]ЛЬШЕ\s+", "", unicodedata.normalize("NFC", label)).strip()
            subject = re.sub(r"[.,]?\s*\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s*клас\w*\.?$", "", title).strip(" .")
            if not subject or len(subject) > 120:
                continue
            subjects[subject].setdefault(grade, clean_url(address))
    if len(subjects) < 8:
        raise ValueError("school index provided too few usable subjects")
    rows = []
    for subject, by_grade in sorted(subjects.items()):
        options_ = sorted(by_grade)
        variants = [{"label": f"{g} клас", "url": by_grade[g], "grades": [g, g]} for g in options_]
        tags = topics_for(subject)
        rows.append(base(source, by_grade[options_[0]], ctx, make_record_id(source["id"], subject), title=subject,
                         description=f"Шкільний онлайн-курс з уроками, конспектами й тестами для {options_[0]}–{options_[-1]} класів." if len(options_) > 1
                         else f"Шкільний онлайн-курс з уроками, конспектами й тестами для {options_[0]} класу.",
                         type="course", tags=tags, scope="national", state="ongoing", format="online",
                         language="Українська", gradeOptions=options_, audience="school", series=source["name"],
                         variants=variants, cost="free" if source.get("freeCourses") else None))
    return rows, []
