"""Optional AI reading of announcement pages with the Claude API.

Enabled when ANTHROPIC_API_KEY (or ANTHROPIC_AUTH_TOKEN) is set and ACCESS_AI is not "off".
Results are cached in data/ai-cache.json by page URL and a hash of its text, so an unchanged
page is never sent twice. ACCESS_AI_LIMIT caps new requests per run (default 80) and
ACCESS_AI_MODEL picks the model (default claude-opus-5-5).
"""
from datetime import date, timedelta
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from threading import Lock

from .text import TOPICS

DEFAULT_MODEL = "claude-opus-5-5"
MAX_PAGE_CHARS = 15000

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
        "organizer": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "audience": {"type": "string", "enum": ["school", "student", "all"], "description": "school = pupils of grades 1-11; student = university students; all = anyone."},
        "grade_min": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "grade_max": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "format": {"type": "string", "enum": ["online", "offline", "hybrid", "unknown"]},
        "location": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "City or venue for in-person events."},
        "cost": {"type": "string", "enum": ["free", "paid", "unknown"], "description": "free only if the page says participation is free."},
        "price": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "opens": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "Registration opening date, YYYY-MM-DD."},
        "deadline": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "Last day to register or apply, YYYY-MM-DD."},
        "start": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "First day of the event, YYYY-MM-DD."},
        "end": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "Last day of the event, YYYY-MM-DD."},
        "ongoing": {"type": "boolean", "description": "True for self-paced courses or programmes open all year with no dates."},
        "registration_url": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "Absolute https link to the registration form or application page, if the page has one."},
        "language": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "Main language of the event in Ukrainian, e.g. Українська, Англійська."},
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
    def __init__(self, cache_path, limit=80, model=DEFAULT_MODEL):
        import anthropic  # imported lazily so the collector runs without the package

        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.limit = limit
        self.calls = 0
        self.disabled = False
        self.path = Path(cache_path)
        self.cache = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.lock = Lock()

    @classmethod
    def from_env(cls, cache_path):
        if os.environ.get("ACCESS_AI", "").lower() == "off":
            return None
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            logging.info("AI extraction off: no ANTHROPIC_API_KEY")
            return None
        try:
            # CI passes unset repository variables as empty strings.
            return cls(cache_path, int(os.environ.get("ACCESS_AI_LIMIT") or 80),
                       os.environ.get("ACCESS_AI_MODEL") or DEFAULT_MODEL)
        except ValueError:
            logging.warning("AI extraction off: ACCESS_AI_LIMIT must be a whole number")
            return None
        except ImportError:
            logging.warning("AI extraction off: the anthropic package is not installed")
            return None

    def extract(self, url, title, text, today):
        """Structured facts for one page, or None when unavailable (budget, errors, refusal)."""
        body = text[:MAX_PAGE_CHARS]
        key = sha256(f"{url}\n{body}".encode()).hexdigest()
        with self.lock:
            if key in self.cache:
                self.cache[key]["seen"] = today
                return self.cache[key]["result"]
            if self.disabled or self.calls >= self.limit:
                return None
            self.calls += 1
        prompt = f"Today is {today}.\nPage URL: {url}\nPage title: {title}\n\n<page>\n{body}\n</page>"
        anthropic = self._anthropic
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=4000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=SYSTEM,
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.RateLimitError:
            logging.warning("AI extraction paused for this run: rate limited")
            self.disabled = True
            return None
        except anthropic.AuthenticationError:
            logging.warning("AI extraction off: the API key was rejected")
            self.disabled = True
            return None
        except anthropic.APIStatusError as exc:
            logging.warning("AI extraction failed for %s: HTTP %s", url, exc.status_code)
            return None
        except anthropic.APIConnectionError:
            logging.warning("AI extraction failed for %s: connection error", url)
            return None
        if response.stop_reason in {"refusal", "max_tokens"}:
            return None
        raw = next((block.text for block in response.content if block.type == "text"), "")
        try:
            result = json.loads(raw)
        except ValueError:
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
