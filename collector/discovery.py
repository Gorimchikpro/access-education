"""Discover public courses and school competitions from official indexes."""
from datetime import date, datetime
from hashlib import sha256
import logging
import re
from urllib.parse import parse_qs, urlencode, urlsplit
import unicodedata
from zoneinfo import ZoneInfo

from .adapters import MONTH, Review, convert
from .http_source import space

DIRECTIONS = {
    "Програмування": r"python|scratch|javascript|програмув|computer science|coding|code|html|веб",
    "Інформатика": r"інформат|інформаційні технології|цифрові навички|кібергігієн|online safety|sql|кар.?єрні шляхи в іт",
    "Штучний інтелект": r"штучн\w+ інтелект|\bші\b|artificial intelligence|\bai\b",
    "Математика": r"математ|алгебр|геометр|math",
    "Фізика": r"фізик|physics",
    "Українська мова": r"українськ\w+ мов",
    "Англійська мова": r"англійськ|english",
    "Історія": r"історі",
    "Філософія": r"філософ",
    "Біологія": r"біолог",
    "Хімія": r"хімі",
    "Інженерія": r"інженер|робот",
    "Мистецтво": r"мистецтв",
    "Географія": r"географ",
    "Астрономія": r"астроном",
    "Література": r"літератур",
    "Німецька мова": r"німецьк",
    "Правознавство": r"правознав|громадянськ",
}
SCHOOL = r"школяр|підлітк|старшоклас|абітурієнт|(?<!к)учнів|дитин|дітей"
COMPETITION = r"олімпіад|турнір|конкурс"
COURSE_PROVIDERS = {"diia", "harvard"}


def tags_for(text):
    return [tag for tag, pattern in DIRECTIONS.items() if re.search(pattern, text, re.I)]


def youtube_link(url):
    parts = urlsplit(url)
    if parts.scheme != "https":
        return None
    host = parts.hostname or ""
    query = parse_qs(parts.query)
    video = query.get("v", [""])[0] if parts.path == "/watch" else ""
    playlist = query.get("list", [""])[0] if parts.path == "/playlist" else ""
    if host == "youtu.be":
        video = parts.path.strip("/")
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com", "www.youtube-nocookie.com", "youtube-nocookie.com"}:
        if parts.path.startswith("/embed/"):
            video = parts.path.split("/")[-1]
    else:
        return None
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
        return "https://www.youtube.com/watch?" + urlencode({"v": video})
    if re.fullmatch(r"[A-Za-z0-9_-]{10,80}", playlist):
        return "https://www.youtube.com/playlist?" + urlencode({"list": playlist})
    return None


def clean_url(url):
    parts = urlsplit(url)
    return parts._replace(fragment="", query="").geturl()


def source_record(source, url, as_of):
    key = sha256(url.encode()).hexdigest()[:14]
    return {"id": f'{source["id"]}-{key}', "organizer": source["name"], "url": url,
            "source": source["id"], "checked": as_of, "added": as_of, "discovered": True}


def pin_course(page, row):
    title = row["title"]
    if not page.text or re.search(r"^(?:access denied|just a moment|not found)", page.text, re.I):
        raise Review("course page did not return content")
    if row["source"] == "prometheus" and not re.search(r"записатись на курс|доступн\w* постійно", page.text, re.I):
        raise Review("active course link not found")
    if row["source"] == "diia" and not re.search(r"освітн|серіал|розпочати", page.text, re.I):
        raise Review("course information not found")
    if row["source"] == "edera" and not re.search(r"edera|ed-era|курс", page.text, re.I):
        raise Review("course page did not return EdEra content")
    if not page.heading and row["source"] not in {"fcc", "khan"} and title.casefold() not in page.text.casefold():
        raise Review("course heading not found")
    patch = {}
    video = course_video(page)
    if video and not row.get("video"):
        patch["video"] = video
    return patch


def course_video(page):
    links = [url for url, label in page.links if re.search(r"лекц|плейлист|lecture|playlist|вбудоване відео|^youtube$", label, re.I)]
    return next((link for url in links if (link := youtube_link(url))), None)


def harvard_video(fetch, page):
    if link := course_video(page):
        return link
    course = urlsplit(page.url).path.split("/")[1]
    for url, _ in page.links:
        parts = urlsplit(url)
        if parts.hostname != "cs50.harvard.edu" or not re.fullmatch(rf"/{re.escape(course)}/(?:20\d{{2}}/)?weeks/[01]/?", parts.path):
            continue
        try:
            lesson = fetch.get(url)
            if link := course_video(lesson):
                return link
        except (OSError, ValueError):
            return None
        break
    return None


def pinned_event(page, row):
    key = row["id"]
    if key.startswith("knu-") and key.endswith("-2027"):
        subject = {"knu-math-2027":"математики", "knu-it-2027":"інформаційних технологій",
                   "knu-coding-2027":"програмування"}[key]
        hit = re.search(rf"Олімпіада з {subject} для школярів та абітурієнтів\s*\([^)]+\)\.\s*(\d{{2}})\.(\d{{2}})", page.text)
        if not hit or "2027" not in page.text:
            raise Review("university calendar date not found")
        day, month = (int(n) for n in hit.groups())
        event = date(2027, month, day).isoformat()
        return {"start": event, "end": event}
    if key == "oa-english-2027":
        hit = re.search(rf"Заявка на участь у Олімпіаді[^.?!]{{0,130}}?\bз (\d{{1,2}}) ({MONTH}) (20\d{{2}}) року до (\d{{1,2}}) ({MONTH}) (20\d{{2}}) року", page.text, re.I)
        if not hit or hit[6] != "2027":
            raise Review("competition enrollment period not found")
        return {"opens": convert(*hit.groups()[:3]), "deadline": convert(*hit.groups()[3:])}
    if key == "ecosoft-2027":
        hit = re.search(rf"відбірковий, триває з (\d{{1,2}})\s+({MONTH})\s+(20\d{{2}}) року до (\d{{1,2}})\s+({MONTH})\s+(20\d{{2}})", page.text, re.I)
        if not hit or hit[6] != "2027":
            raise Review("Ecosoft application dates not found")
        return {"opens": convert(*hit.groups()[:3]), "deadline": convert(*hit.groups()[3:])}
    raise Review("unsupported pinned event")


PINNED_EVENTS = {"knu-math-2027", "knu-it-2027", "knu-coding-2027", "oa-english-2027", "ecosoft-2027"}


def course_links(fetch, source, best_known, as_of, provider):
    index = fetch.get(source.get("index", source["url"]))
    host = urlsplit(index.url).hostname
    outcomes = {}
    eligible = {}
    for url, label in index.links:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname != host:
            continue
        if provider == "diia":
            if not re.fullmatch(r"/courses/[a-z0-9-]+/?", parts.path) or not re.search(SCHOOL, label, re.I):
                continue
        else:
            if not re.fullmatch(r"/(?:x|scratch|python|web|sql|ai|r|cybersecurity|technology)/?", parts.path) or not re.match(r"CS50", label):
                continue
        eligible[clean_url(url).rstrip("/")] = label
    if not eligible:
        raise Review("no supported course links on the index")
    for url, label in list(eligible.items())[:20]:
        if url.rstrip("/") in best_known:
            continue
        try:
            page = fetch.get(url+'/' if provider == "harvard" else url)
            if provider == "diia" and not page.heading:
                continue
            title = page.heading if provider == "diia" else label
            if not title or len(title) > 130:
                continue
            tags = tags_for(title)
            if provider == "harvard" and not tags:
                tags = ["Інформатика"]
            summary = space(page.description)
            if not summary or len(summary) > 220 or re.search(r"дія.освіта.*(?:платформа|безоплатна)", summary, re.I):
                summary = "Навчальний серіал на Дія.Освіта." if provider == "diia" else "Навчальні матеріали, лекції та практичні завдання Harvard CS50."
            row = {**source_record(source, page.url, as_of), "title": title, "description": summary,
                   "category": "tech" if provider == "harvard" or any(tag in {"Програмування", "Інформатика", "Штучний інтелект"} for tag in tags) else "program", "tags": tags, "kind": "course", "scope": "global",
                   "state": "ongoing", "format": "online", "language": "Українська" if provider == "diia" else "Англійська"}
            if provider == "harvard":
                if not re.search(r"open(course)?ware|for free|free certificate", page.text, re.I):
                    continue
                row["cost"] = "free"
                if link := harvard_video(fetch, page):
                    row["video"] = link
            row.update(pin_course(page, row))
            outcomes[row["id"]] = row
        except (ValueError, OSError) as exc:
            logging.warning("%s course %s: %s", source["id"], urlsplit(url).path, exc)
    return list(outcomes.values()), []


def olympiad_links(fetch, source, best_known, as_of):
    index = fetch.get(source.get("index", source["url"]))
    domain = (urlsplit(index.url).hostname or "").removeprefix("www.")
    candidates, approved = {}, []
    for url, label in index.links:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in {domain, "www."+domain} or not label or len(label) > 250:
            continue
        if parts.fragment or not re.search(COMPETITION, label, re.I):
            continue
        normalized = parts._replace(fragment="").geturl()
        if normalized.rstrip("/") in best_known or normalized.rstrip("/") == index.url.rstrip("/"):
            continue
        if parts.path in {"", "/", "/contests", "/olimp"} and not parts.query:
            continue
        candidates[normalized] = {"url": normalized, "title": label, "source": source["id"], "status": "pending_review"}
    for url, candidate in list(candidates.items())[:6]:
        if re.search(r"результат|підсум|скасовано", candidate["title"], re.I):
            continue
        try:
            article = fetch.get(url)
        except (OSError, ValueError):
            continue
        title = article.heading or candidate["title"]
        if not re.search(COMPETITION, title, re.I) or not re.search(SCHOOL, article.text, re.I):
            continue
        if re.search(r"студентськ|результат|підсум|скасовано", title, re.I):
            continue
        deadlines = set()
        for m in re.finditer(rf"(?:реєстрац\w+|реєструва\w+|поданн\w+ заявок)[^.?!]{{0,130}}?\bдо\s+(\d{{1,2}})\s+({MONTH})\s+(20\d{{2}})", article.text, re.I):
            try:
                deadlines.add(convert(*m.groups()))
            except ValueError:
                continue
        if len(deadlines) != 1 or max(deadlines) < as_of:
            continue
        deadline = next(iter(deadlines))
        row = {**source_record(source, url, as_of), "title": title[:180], "kind": "olympiad",
               "description": "Шкільне змагання. Повні умови участі оприлюднив організатор.",
               "category": "olympiad", "tags": tags_for(title), "scope": source.get("scope", "national"),
               "deadline": deadline}
        grade = re.search(r"(\d{1,2})\s*[–—-]\s*(\d{1,2})\s+клас", article.text, re.I)
        if grade and 1 <= int(grade[1]) <= int(grade[2]) <= 12:
            row["grades"] = [int(grade[1]), int(grade[2])]
        approved.append(row)
        candidates.pop(url)
    return approved, list(candidates.values())


def naurok(fetch, source, as_of):
    page = fetch.get(source["url"])
    season = re.search(r"^([IVXLCDM]+).*\((?:Осінь|Зима|Весна|Літо) (20\d{2})\)", page.heading)
    dates = re.search(r"Реєстрація\s+(\d{2})\.(\d{2})\s*[–—-]\s*(\d{2})\.(\d{2}).{0,35}?Олімпіада\s+(\d{2})\.(\d{2})\s*[–—-]\s*(\d{2})\.(\d{2})", page.text)
    section = re.search(r"Перелік олімпіад\s+(.*?)\s+Для вчителя", page.text)
    if not season or not dates or not section:
        raise Review("session heading, dates or subjects missing")
    number, year = season.groups()
    values = [int(n) for n in dates.groups()]
    opens, deadline, start, end = [date(int(year), values[i+1], values[i]).isoformat() for i in (0, 2, 4, 6)]
    if opens > deadline or start > end:
        raise Review("session crosses calendar years")
    subjects = re.findall(r"(.+?)\s+(\d{1,2}(?:\s*[–—,-]\s*\d{1,2})?)\s+клас(?=\s|$)", section[1])
    if len(subjects) < 5:
        raise Review("subject list changed")
    free = "Участь безкоштовна" in page.text
    student = next((link for link, label in page.links if urlsplit(link).hostname == "naurok.ua"
                    and urlsplit(link).path == "/reg" and "як учень" in label.lower()), None)
    result = []
    for subject, grades in subjects:
        subject = subject.strip()
        bounds = [int(n) for n in re.findall(r"\d+", grades)]
        record = {**source_record(source, page.url, as_of),
                  "id": f"naurok-{year}-{number.lower()}-{sha256(subject.encode()).hexdigest()[:10]}",
                  "title": subject+" — олімпіада «На Урок»", "description": f"{number} інтернет-олімпіада, {grades} клас.",
                  "kind": "olympiad", "category": "olympiad", "tags": tags_for(subject), "scope": "national",
                  "format": "online", "opens": opens, "deadline": deadline, "start": start, "end": end,
                  "series": "Олімпіади «На Урок»"}
        if all(1 <= n <= 12 for n in bounds):
            if "," in grades:
                record["gradeOptions"] = bounds
            else:
                record["grades"] = [min(bounds), max(bounds)]
        if free:
            record["cost"] = "free"
        if student:
            record.update(registration=student, applicationMode="either",
                          applicationSteps=["На сайті «На Урок» створи обліковий запис учня або увійди.",
                                            "Обери свій предмет. Якщо тебе вже зареєструвала школа, використай пароль від учителя."])
        result.append(record)
    return result


def school_courses(fetch, source, as_of):
    index = fetch.get(source["url"])
    domain = urlsplit(index.url).hostname
    grades = {}
    for url, _ in index.links:
        parts = urlsplit(url)
        grade = re.fullmatch(r"/course_category/(\d{1,2})-klas/?", parts.path)
        if parts.scheme == "https" and parts.hostname == domain and grade and 1 <= int(grade[1]) <= 12:
            grades[int(grade[1])] = clean_url(url)
    if len(grades) < 6:
        raise Review("school grade pages not found")
    courses = {}
    for grade, url in sorted(grades.items()):
        try:
            page = fetch.get(url)
        except (OSError, ValueError) as exc:
            logging.warning("school catalogue grade %s: %s", grade, exc)
            continue
        for address, label in page.links:
            parts = urlsplit(address)
            if parts.scheme != "https" or parts.hostname != domain or not re.fullmatch(r"/courses/course-v1(?::|%3A)[^/]+/about/?", parts.path, re.I):
                continue
            title = re.sub(r"^Д[ІI]ЗНАТИСЯ Б[ІI]ЛЬШЕ\s+", "", unicodedata.normalize("NFC", label)).strip()
            if not title or len(title) > 150:
                continue
            entry = courses.setdefault(clean_url(address), (title, set()))
            entry[1].add(grade)
    if len(courses) < 25:
        raise Review("school index provided too few usable courses")
    records = []
    video_budget = 10
    for url, (title, available_grades) in courses.items():
        tags = tags_for(title)
        record = {**source_record(source, url, as_of), "title": title,
                  "description": "Шкільний курс із навчальними матеріалами та завданнями.",
                  "category": "tech" if any(tag in tags for tag in ("Інформатика", "Програмування")) else "program",
                  "tags": tags, "kind": "course", "scope": "national", "state": "ongoing",
                  "format": "online", "language": "Українська", "gradeOptions": sorted(available_grades),
                  "series": source["name"]}
        if video_budget and 8 in available_grades and any(tag in tags for tag in ("Інформатика", "Математика", "Фізика", "Хімія", "Біологія", "Історія")):
            video_budget -= 1
            try:
                if link := course_video(fetch.get(url)):
                    record["video"] = link
            except (OSError, ValueError) as exc:
                logging.warning("school course video %s: %s", urlsplit(url).path, exc)
        records.append(record)
    return records


def hack_club_programs(fetch, source, as_of):
    import json

    api = "https://hackclub.com/api/v1/events?status=upcoming,ongoing&limit=50"
    payload = json.loads(fetch.get(api, json_api=True).text)
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise Review("unexpected Hack Club Events API response")
    results = []
    for event in payload["data"]:
        if not isinstance(event, dict) or event.get("format") != "online" or event.get("status") not in {"ongoing", "upcoming"}:
            continue
        url, name, external_id = (event.get(key) for key in ("url", "name", "id"))
        if not all(isinstance(value, str) and value for value in (url, name, external_id)):
            continue
        host = urlsplit(url).hostname or ""
        if urlsplit(url).scheme != "https" or not host.endswith(".hackclub.com") or not re.fullmatch(r"rec[A-Za-z0-9]+", external_id) or len(name) > 130:
            continue
        try:
            start = date.fromisoformat(event.get("startDate") or "").isoformat()
            end = date.fromisoformat(event.get("endDate") or "").isoformat()
        except (ValueError, TypeError):
            continue
        if end < as_of or end < start:
            continue
        info = event.get("description") or ""
        is_hackathon = bool(re.search(r"\b(?:online|virtual) hackathon\b|\bgame jam\b", f"{name} {info}", re.I))
        row = {**source_record(source, url, as_of), "id":"hack-club-"+external_id.lower(),
               "title": name + " · Hack Club", "description": "Практичний проєкт для підлітків із міжнародної програми Hack Club.",
               "kind": "olympiad" if is_hackathon else "course", "category": "tech", "tags": ["Програмування"],
               "scope": "global", "format": "online", "cost": "free", "language":"Англійська", "age":[13,18],
               "start": start, "end": end, "state": "upcoming" if start > as_of else "ongoing",
               "eligibility":"Підлітки з різних країн. Умови подання проєкту та участі в спільноті вказані в програмі."}
        if is_hackathon:
            row["activity"] = "hackathon"
        results.append(row)
    return results


def hack_club_calendar(fetch, source, best_known, as_of):
    index = fetch.get(source["url"])
    if "OnlineEventAttendanceMode" not in index.text:
        raise Review("Hack Club calendar markup changed")
    candidates = {}
    for url, label in index.links:
        marker = "https://schema.org/OnlineEventAttendanceMode"
        if not label.startswith("Online ") or marker not in label or urlsplit(url).scheme != "https":
            continue
        title, dates = label.removeprefix("Online ").split(marker, 1)
        window = re.findall(r"\b(20\d{2}-\d{2}-\d{2})T", dates)
        clean = clean_url(url).rstrip("/")
        if len(window) < 2 or window[-1] < as_of or clean in best_known:
            continue
        candidates[clean] = {"url": clean, "title": space(title)[:180], "source": source["id"],
                             "status": "pending_review"}
    return list(candidates.values())


def ilearn_webinars(fetch, source, as_of):
    about = fetch.get("https://ilearn.org.ua/page/about")
    if not re.search(r"без(?:платна|коштовна|оплатна) освітня онлайн.платформа", about.text, re.I):
        raise Review("iLearn free access policy not found")
    page = fetch.get(source["url"])
    today = date.fromisoformat(as_of)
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
        identifier = sha256(f"{subject}-{start}".encode()).hexdigest()[:12]
        rows.append({**source_record(source, url, as_of), "id":f"ilearn-{identifier}",
                     "title":f"{subject} · вебінар iLearn", "description":f"Підготовка до НМТ наживо. Початок о {time} за розкладом iLearn.",
                     "kind":"course", "activity":"webinar", "category":"program", "tags":tags_for(subject),
                     "scope":"national", "language":"Українська", "format":"online", "cost":"free",
                     "state":"ongoing", "start":start.isoformat(), "end":start.isoformat()})
    if not rows:
        raise Review("no upcoming iLearn webinars in the public schedule")
    return rows


def discover(fetch, source, best_known, as_of):
    mode = source["discovery"]
    if mode in COURSE_PROVIDERS:
        return course_links(fetch, source, best_known, as_of, mode)
    if mode == "olympiad":
        return olympiad_links(fetch, source, best_known, as_of)
    if mode == "naurok":
        return naurok(fetch, source, as_of), []
    if mode == "vseosvita":
        return vseosvita(fetch, source, as_of), []
    if mode == "atcoder":
        return atcoder(fetch, source, as_of), []
    if mode == "school":
        return school_courses(fetch, source, as_of), []
    if mode == "hackclub":
        return hack_club_programs(fetch, source, as_of), []
    if mode == "hackclub-calendar":
        return [], hack_club_calendar(fetch, source, best_known, as_of)
    if mode == "ilearn":
        return ilearn_webinars(fetch, source, as_of), []
    raise ValueError("unknown discovery type")


def vseosvita(fetch, source, as_of):
    index = fetch.get(source["url"])
    editions = {}
    for url, label in index.links:
        parts = urlsplit(url)
        match = re.fullmatch(r"/olympiad/s(\d+)(?:/index)?/?", parts.path)
        if parts.hostname == "vseosvita.ua" and match and "олімпіад" in label.lower():
            editions[int(match[1])] = clean_url(url)
    page = fetch.get(editions[max(editions)] if editions else source["featured"])
    season = re.search(r"Зима\s*[—–-]\s*(20\d{2})/(20\d{2})", page.text)
    window = re.search(r"Проходження олімпіади:\s*з (\d{1,2}) (грудня) по (\d{1,2}) (лютого)", page.text)
    subjects = re.search(r"Обирай свою олімпіаду\s*\(\d+\)\s+(.*?)\s+Переваги олімпіад", page.text)
    office = next((url for url, label in page.links if label == "Кабінет олімпіади"
                   and urlsplit(url).hostname == "vseosvita.ua"), None)
    regulation_url = next((url for url,label in page.links if "Положення про дистанційну олімпіаду" in label
                           and (urlsplit(url).hostname or "").endswith(".vseosvita.ua")), None)
    if not all((season, window, subjects, office, regulation_url)):
        raise Review("season, subjects, regulation or registration cabinet missing")
    start = convert(window[1], window[2], season[1])
    end = convert(window[3], window[4], season[2])
    regulation = fetch.get(regulation_url, pdf=True)
    opening = re.search(rf"Прийом заявок здійснюється в термін з (\d{{1,2}}) ({MONTH}) (20\d{{2}})", regulation.text)
    if not opening:
        raise Review("registration opening missing")
    opens = convert(*opening.groups())
    fee = re.search(r"внесок за одного учасника однієї олімпіади становить\s*(\d+)\s*грн", page.text, re.I)
    free = bool(re.search(r"Олімпіада з української мови БЕЗПЛАТНА", page.text, re.I))
    listing = re.sub(r"Дошкілля дошкільнята\s*\d+\s*[—–-]\s*\d+\s*років|Завжди безплатно", "", subjects[1])
    choices = re.findall(r"([А-ЯІЇЄҐа-яіїєґ’ʼ' -]+?)\s+(\d{1,2})\s*[—–-]\s*(\d{1,2})\s*класи", listing)
    if len(choices) < 10:
        raise Review("subject list changed")
    result = []
    for subject, grade_from, grade_to in choices:
        subject = subject.strip()
        stated = re.findall(rf"\d+\.\s*{re.escape(subject)}\s+(\d{{1,2}})\s*[—–-]\s*(\d{{1,2}})\s*класи", regulation.text, re.I)
        grades = sorted({grade for low, high in (stated or [(grade_from, grade_to)])
                         for grade in range(int(low), int(high)+1)})
        item = {**source_record(source, page.url, as_of),
                "id": f"vseosvita-{season[2]}-{sha256(subject.encode()).hexdigest()[:10]}",
                "title": subject+" — зимова олімпіада «Всеосвіта»",
                "description": "Предметна олімпіада «Інтелектуальна віхола».",
                "kind": "olympiad", "category": "olympiad", "tags": tags_for(subject), "scope": "national",
                "format": "hybrid", "opens": opens, "start": start, "end": end, "state": "open",
                "gradeOptions": grades, "registration": office, "applicationMode": "school",
                "series": "Зимові олімпіади «Всеосвіта»", "language": "Українська",
                "eligibility": "Граничну дату подання заявки організатор окремо не вказав. Завдання доступні до кінця сезону.",
                "applicationSteps": ["Попроси вчителя додати учасника й обрати предмет у кабінеті олімпіади.",
                                     "Отримай від учителя код доступу і відкрий завдання в кабінеті учня."]}
        if subject == "Українська мова" and free:
            item["cost"] = "free"
        elif fee:
            item.update(cost="paid", price=f"{fee[1]} грн за предмет у базовому пакеті")
        result.append(item)
    return result



def atcoder(fetch, source, as_of):
    page = fetch.get(source["url"])
    items = {}
    schedule_text = page.text.split("Recent Contests", 1)[0]
    for url, label in page.links:
        parts = urlsplit(url)
        match = re.fullmatch(r"/contests/abc(\d+)", parts.path)
        if parts.hostname != "atcoder.jp" or not match or "Beginner Contest" not in label:
            continue
        title = "AtCoder Beginner Contest " + match[1]
        if not re.search(rf"{re.escape(title)}(?!\d)", schedule_text):
            continue
        try:
            contest = fetch.get(url)
        except (OSError, ValueError) as exc:
            logging.warning("AtCoder ABC%s: %s", match[1], exc)
            continue
        when = re.search(r"Contest Duration:\s*(20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}[+-]\d{4})", contest.text)
        if not when or not re.search(r"\bRegister\b", contest.text):
            continue
        moment = datetime.strptime(when[1], "%Y-%m-%d %H:%M:%S%z").astimezone(ZoneInfo("Europe/Kyiv"))
        day = moment.date().isoformat()
        if day < as_of:
            continue
        items[match[1]] = {**source_record(source, url, as_of), "id": "atcoder-abc"+match[1], "title": title,
                           "description": "Відкритий раунд з алгоритмічного програмування.", "kind": "olympiad",
                           "category": "tech", "tags": ["Програмування", "Інформатика"], "scope": "global",
                           "format": "online", "state": "open", "start": day, "end": day, "registration": url,
                           "applicationMode": "individual", "cost": "free", "series": "AtCoder Beginner Contest",
                           "eligibility": f"Початок о {moment:%H:%M} за київським часом. Рейтинговий діапазон зазначено в оголошенні.",
                           "applicationSteps": ["Увійди до AtCoder або створи обліковий запис.", "Відкрий сторінку раунду та обери Register."]}
        if len(items) >= 6:
            break
    if not items:
        raise Review("no dated Beginner Contests with a registration control")
    return list(items.values())

