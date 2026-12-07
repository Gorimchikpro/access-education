"""Shared text helpers: dates in Ukrainian and English, topics, links."""
from datetime import date, datetime
import re
from urllib.parse import parse_qs, urlencode, urlsplit


def space(value):
    return re.sub(r"\s+", " ", value or "").strip()


MONTHS = {name: i for i, name in enumerate(
    "січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня".split(), 1)}
MONTH = "|".join(MONTHS)
EN_MONTHS = {name: i for i, name in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
EN_MONTH = "|".join(EN_MONTHS) + "|" + "|".join(m[:3] for m in EN_MONTHS)
DASH = "[-–—−]"


def convert(day, month, year):
    """Build an ISO date from a Ukrainian genitive month name."""
    return date(int(year), MONTHS[month.lower()], int(day)).isoformat()


def en_date(month, day, year):
    key = month.lower()
    number = EN_MONTHS.get(key) or next(i for name, i in EN_MONTHS.items() if name.startswith(key[:3]))
    return date(int(year), number, int(day)).isoformat()


def dates_in(text):
    """All explicit dates found in text, as ISO strings (Ukrainian, English, numeric)."""
    found = []
    for m in re.finditer(rf"\b(\d{{1,2}})\s+({MONTH})\s+(20\d{{2}})", text, re.I):
        found.append((m.start(), _safe(convert, *m.groups())))
    for m in re.finditer(rf"\b({EN_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})", text, re.I):
        found.append((m.start(), _safe(en_date, *m.groups())))
    for m in re.finditer(rf"\b(\d{{1,2}})\s+({EN_MONTH})\.?,?\s+(20\d{{2}})", text, re.I):
        found.append((m.start(), _safe(lambda d, mo, y: en_date(mo, d, y), *m.groups())))
    for m in re.finditer(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b", text):
        found.append((m.start(), _safe(lambda d, mo, y: date(int(y), int(mo), int(d)).isoformat(), *m.groups())))
    return [value for _, value in sorted(found) if value]


def _safe(fn, *args):
    try:
        return fn(*args)
    except (ValueError, KeyError, StopIteration):
        return None


def iso_day(value):
    """Normalise an ISO datetime or date string to YYYY-MM-DD, or None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return None


TOPICS = {
    "Програмування": r"python|scratch|javascript|java\b|c\+\+|програмув|coding|code\b|developer|веброзроб|web dev|html|алгоритм|competitive programming",
    "Інформатика": r"інформат|computer science|cs50|кібер|cyber|sql|інформаційн\w+ технолог|цифров\w+ навич",
    "Штучний інтелект": r"штучн\w+ інтелект|\bші\b|artificial intelligence|\bai\b|machine learning|машинн\w+ навчан|\bml\b|llm|нейромереж",
    "Дані": r"data science|аналіз даних|data analy|big data|статистик",
    "Математика": r"математ|алгебр|геометр|\bmath",
    "Фізика": r"фізик|physics",
    "Астрономія": r"астроном|космос|space|astronom",
    "Біологія": r"біолог|biolog|медицин|health|біотех",
    "Хімія": r"хімі|chemistr",
    "Екологія": r"еколог|climate|клімат|довкілл|sustainab|environment",
    "Інженерія": r"інженер|engineer|робот|robot|hardware|arduino|електрон",
    "Географія": r"географ",
    "Історія": r"історі|history",
    "Українська мова": r"українськ\w+ мов|українськ\w+ літератур",
    "Англійська мова": r"англійськ|english",
    "Іноземні мови": r"німецьк|французьк|іспанськ|польськ|german|french|spanish",
    "Література": r"літератур|literature",
    "Мистецтво": r"мистецтв|\bart\b|музик|дизайн|design|фото|кіно|творч",
    "Підприємництво": r"підприємн|бізнес|business|стартап|startup|фінанс|financ|маркетинг|економ",
    "Право й суспільство": r"правознав|право\b|громадянськ|демократ|civic|policy|суспільств|медіаграмот|журналіст",
    "Психологія": r"психолог|soft skills|лідерств|leadership|комунікац",
    "Ігри": r"game jam|gamedev|ігор|game dev|unity|godot",
    "Блокчейн": r"blockchain|web3|crypto|блокчейн",
}
_TOPIC_RE = {tag: re.compile(pattern, re.I) for tag, pattern in TOPICS.items()}


def topics_for(*texts):
    text = " ".join(t for t in texts if t)
    return [tag for tag, pattern in _TOPIC_RE.items() if pattern.search(text)]


SCHOOL = r"школяр|підлітк|старшоклас|абітурієнт|(?<!к)учн[іяе]|дитин|дітей|high school|teen|secondary school|pupils|students aged|grade \d|\d{1,2}\s*[–—-]\s*\d{1,2}\s+клас"
STUDENT = r"студент|university students|undergrad|college students|для студентів|молод[іь]"


def grades_in(text):
    match = re.search(rf"(\d{{1,2}})\s*{DASH}\s*(\d{{1,2}})(?:\s*-?х)?\s+клас", text, re.I)
    if match and 1 <= int(match[1]) <= int(match[2]) <= 12:
        return [int(match[1]), int(match[2])]
    match = re.search(rf"grades?\s+(\d{{1,2}})\s*{DASH}\s*(\d{{1,2}})", text, re.I)
    if match and 1 <= int(match[1]) <= int(match[2]) <= 12:
        return [int(match[1]), int(match[2])]
    return None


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


def host_of(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def shorten(text, limit=240):
    text = space(text)
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:—-")
    return cut + "…"
