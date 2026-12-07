"""Optional AI reading of announcement pages with the Google Gemini API (free tier).

Enabled when GEMINI_API_KEY is set and ACCESS_AI is not "off". Results are cached in
data/ai-cache.json by page URL and a hash of its text, so an unchanged page is never sent twice.

Settings (all optional):
  ACCESS_AI_MODEL     model ID, default gemini-3.5-flash-lite (free of charge)
  ACCESS_AI_LIMIT     new requests per run, default 80
  ACCESS_AI_INTERVAL  seconds between requests, default 5, to stay inside free-tier rate limits

On the free tier Google may use requests to improve its products. Only public announcement
pages are sent.
"""
from datetime import date, timedelta
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from threading import Lock
from time import monotonic, sleep

from .text import TOPICS

DEFAULT_MODEL = "gemini-3.5-flash-lite"
MAX_PAGE_CHARS = 15000


def _text(description=None):
    return {"type": ["string", "null"], **({"description": description} if description else {})}


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["is_opportunity", "type", "title", "summary", "organizer", "audience", "grade_min", "grade_max",
                 "format", "location", "cost", "price", "opens", "deadline", "start", "end", "ongoing",
                 "registration_url", "language", "topics"],
    "properties": {
        "is_opportunity": {"type": "boolean", "description": "True only if the page announces one specific olympiad, contest, hackathon, course, webinar, school, camp, grant or programme that people can still join or apply to."},
        "type": {"type": "string", "enum": ["olympiad", "contest", "hackathon", "course", "webinar", "program"]},
        "title": {"type": "string", "description": "Official name of the opportunity, in the page's language, without dates or emojis."},
        "summary": {"type": "string", "description": "One or two sentences in Ukrainian: what participants do and who it is for. At most 220 characters."},
        "organizer": _text(),
        "audience": {"type": "string", "enum": ["school", "student", "adult", "all"], "description": "school = pupils of grades 1-11; student = university students; adult = 18+ only; all = anyone."},
        "grade_min": {"type": ["integer", "null"]},
        "grade_max": {"type": ["integer", "null"]},
        "format": {"type": "string", "enum": ["online", "offline", "hybrid", "unknown"]},
        "location": _text("City or venue for in-person events."),
        "cost": {"type": "string", "enum": ["free", "paid", "unknown"], "description": "free only if the page says participation is free."},
        "price": _text(),
        "opens": _text("Registration opening date, YYYY-MM-DD."),
        "deadline": _text("Last day to register or apply, YYYY-MM-DD."),
        "start": _text("First day of the event, YYYY-MM-DD."),
        "end": _text("Last day of the event, YYYY-MM-DD."),
        "ongoing": {"type": "boolean", "description": "True for self-paced courses or programmes open all year with no dates."},
        "registration_url": _text("Absolute https link to the registration form or application page, if the page has one."),
        "language": _text("Main language of the event in Ukrainian, e.g. Українська, Англійська."),
        "topics": {"type": "array", "items": {"type": "string", "enum": list(TOPICS)}},
    },
}

SYSTEM = """You extract facts about educational opportunities from web pages for a Ukrainian catalog \
of olympiads, contests, hackathons, courses and webinars.

Rules:
- Use only facts stated on the page. Never guess a date, grade range, price or link; use null instead.
- Resolve dates written without a year relative to the page context and today's date given below.
- News about results, winners, past events or general education news is not an opportunity.
- An event whose registration and dates have all passed is not an opportunity.
- The summary is in Ukrainian, plain and specific, without marketing words."""


class Extractor:
    def __init__(self, cache_path, limit=80, model=DEFAULT_MODEL, interval=5.0, api_key=None):
        from google import genai  # imported lazily so the collector runs without the package
        from google.genai import errors, types

        self._errors, self._types = errors, types
        self.client = genai.Client(api_key=api_key or os.environ.get("GEMINI_API_KEY"))
        self.model = model
        self.limit = limit
        self.interval = interval
        self.calls = 0
        self.disabled = False
        self.path = Path(cache_path)
        self.cache = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.lock = Lock()
        self.pace = Lock()
        self.next_slot = 0.0

    @classmethod
    def from_env(cls, cache_path):
        if os.environ.get("ACCESS_AI", "").lower() == "off":
            return None
        if not os.environ.get("GEMINI_API_KEY"):
            logging.info("AI extraction off: no GEMINI_API_KEY")
            return None
        try:
            # CI passes unset repository variables as empty strings.
            return cls(cache_path, int(os.environ.get("ACCESS_AI_LIMIT") or 80),
                       os.environ.get("ACCESS_AI_MODEL") or DEFAULT_MODEL,
                       float(os.environ.get("ACCESS_AI_INTERVAL") or 5))
        except ValueError:
            logging.warning("AI extraction off: ACCESS_AI_LIMIT and ACCESS_AI_INTERVAL must be numbers")
            return None
        except ImportError:
            logging.warning("AI extraction off: the google-genai package is not installed")
            return None

    def _wait_turn(self):
        """Space requests out across the collector's worker threads."""
        with self.pace:
            delay = self.next_slot - monotonic()
            if delay > 0:
                sleep(delay)
            self.next_slot = monotonic() + self.interval

    def extract(self, url, title, text, today):
        """Structured facts for one page, or None when unavailable (budget, quota, errors, blocked output)."""
        body = text[:MAX_PAGE_CHARS]
        key = sha256(f"{url}\n{body}".encode()).hexdigest()
        with self.lock:
            if key in self.cache:
                self.cache[key]["seen"] = today
                return self.cache[key]["result"]
            if self.disabled or self.calls >= self.limit:
                return None
            self.calls += 1
        self._wait_turn()
        if self.disabled:
            return None
        prompt = f"Today is {today}.\nPage URL: {url}\nPage title: {title}\n\n<page>\n{body}\n</page>"
        errors, types = self._errors, self._types
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM,
                    response_mime_type="application/json",
                    response_json_schema=SCHEMA,
                    temperature=0,
                    max_output_tokens=2000,
                ),
            )
        except errors.APIError as exc:
            message = str(exc)
            if exc.code == 429:
                logging.warning("AI extraction paused for this run: Gemini free-tier quota reached")
                self.disabled = True
            elif exc.code in (401, 403) or "API_KEY" in message or "API key" in message:
                logging.warning("AI extraction off: the Gemini API key was rejected")
                self.disabled = True
            elif exc.code == 404:
                logging.warning("AI extraction off: model %s is not available, set ACCESS_AI_MODEL", self.model)
                self.disabled = True
            else:
                logging.warning("AI extraction failed for %s: HTTP %s", url, exc.code)
            return None
        except Exception as exc:  # network errors from the HTTP client; one page must not stop the run
            logging.warning("AI extraction failed for %s: %s", url, type(exc).__name__)
            return None
        candidate = (response.candidates or [None])[0]
        reason = getattr(getattr(candidate, "finish_reason", None), "name", "STOP")
        if candidate is None or reason != "STOP" or not response.text:
            return None
        try:
            result = json.loads(response.text)
        except ValueError:
            return None
        if not isinstance(result, dict):
            return None
        with self.lock:
            self.cache[key] = {"url": url, "seen": today, "result": result}
        return result

    def save(self, today):
        cutoff = (date.fromisoformat(today) - timedelta(days=90)).isoformat()
        with self.lock:
            kept = {k: v for k, v in self.cache.items() if v.get("seen", today) >= cutoff}
        self.path.write_text(json.dumps(kept, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        logging.info("AI extraction: %d new requests, %d cached pages", self.calls, len(kept))
