import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from collector.extract import analyze, heuristic, kind_of
from collector.model import Invalid, last_day, normalize, validate
from collector.net import Html, Page
from collector.pinned import REFRESHERS, Review
from collector.run import build, finalize, merge, read
from collector.sources import Context, PLUGINS, collectors
from collector.sources.api import devpost_dates, mlh_season, parse_codeforces, parse_devpost, parse_mlh
from collector.sources.courses import parse_openedx
from collector.sources.feeds import parse_feed
from collector.text import dates_in, grades_in, topics_for, youtube_link

DATA = Path(__file__).resolve().parents[1] / "data"
TODAY = "2026-12-07"


class Offline:
    def get(self, url, **kwargs):
        raise ConnectionError("offline")

    def get_json(self, url):
        raise ConnectionError("offline")


class Pages:
    """A fetcher returning prepared pages by URL."""

    def __init__(self, pages):
        self.pages = pages

    def get(self, url, **kwargs):
        if url not in self.pages:
            raise ConnectionError(url)
        return self.pages[url]


class DataTests(TestCase):
    def setUp(self):
        self.sources = read(DATA / "sources.json")
        self.records = read(DATA / "editorial.json")
        self.ids = {s["id"] for s in self.sources}

    def test_curated_records_are_valid(self):
        rows = finalize(self.records, self.sources, "2020-01-01", {})
        self.assertEqual(len(rows), len({r["id"] for r in self.records}))

    def test_every_collector_and_refresher_exists(self):
        for source in self.sources:
            for kind, _ in collectors(source):
                self.assertIn(kind, PLUGINS, source["id"])
        for record in self.records:
            if record.get("refresh"):
                self.assertIn(record["refresh"], REFRESHERS, record["id"])

    def test_invalid_discovered_rows_are_dropped_but_curated_rows_fail(self):
        bad = {**self.records[0], "id": "Bad ID"}
        with self.assertRaises(Invalid):
            finalize([bad], self.sources, TODAY, {})
        self.assertEqual(finalize([{**bad, "discovered": True}], self.sources, TODAY, {}), [])


class ModelTests(TestCase):
    def test_type_is_derived_from_legacy_fields(self):
        base = {"title": "Олімпіада з фізики", "kind": "olympiad", "category": "olympiad"}
        self.assertEqual(normalize(base)["type"], "olympiad")
        self.assertEqual(normalize({**base, "title": "Конкурс есе", "category": "creative"})["type"], "contest")
        self.assertEqual(normalize({**base, "activity": "hackathon"})["type"], "hackathon")
        self.assertEqual(normalize({"title": "Python", "kind": "course"})["type"], "course")

    def test_audience_and_expiry(self):
        o = normalize({"title": "Курс", "type": "course", "grades": [8, 9]})
        self.assertEqual(o["audience"], "school")
        self.assertEqual(last_day({"type": "contest", "start": "2026-12-10"}), "2026-12-10")
        self.assertIsNone(last_day({"type": "course", "start": "2026-12-10"}))

    def test_closed_records_expire_after_grace_period(self):
        sources = [{"id": "s", "name": "S"}]
        row = {"id": "x-1", "title": "Хакатон", "organizer": "S", "url": "https://e.org/x", "source": "s",
               "checked": TODAY, "added": TODAY, "scope": "global", "type": "hackathon", "end": "2026-10-01", "discovered": True}
        self.assertEqual(finalize([row], sources, TODAY, {}), [])
        self.assertEqual(len(finalize([{**row, "end": "2026-11-30"}], sources, TODAY, {})), 1)

    def test_merge_prefers_curated_record(self):
        curated = {"id": "a", "title": "Hack Day", "url": "https://a.org", "start": "2027-01-01", "description": "x"}
        found = {**curated, "id": "b", "url": "https://b.org", "discovered": True}
        self.assertEqual([o["id"] for o in merge([found, curated])], ["a"])
        course = {"id": "prom-x", "type": "course", "title": "Просто про гроші", "url": "https://prometheus.org.ua/free/x/"}
        mirror = {**course, "id": "prometheus-1", "url": "https://courses.prometheus.org.ua/courses/v1:X", "discovered": True}
        other = {**course, "id": "other-1", "url": "https://other.org/x"}
        self.assertEqual(sorted(o["id"] for o in merge([mirror, course, other])), ["other-1", "prom-x"])
        listed = {"id": "cosmo", "title": "Cosmo Hacks", "url": "https://cosmo.devpost.com/", "start": "2026-12-19"}
        api = {**listed, "id": "devpost-1", "url": "https://cosmo.devpost.com", "deadline": "2027-01-18", "start": None, "discovered": True}
        self.assertEqual([o["id"] for o in merge([api, listed])], ["cosmo"])

    def test_validation_rejects_bad_links_and_ranges(self):
        good = normalize({"id": "ok-1", "title": "T", "organizer": "O", "url": "https://x.org", "source": "s",
                          "checked": TODAY, "added": TODAY, "scope": "global", "type": "course"})
        validate(good, {"s"})
        for patch_ in ({"url": "http://x.org"}, {"grades": [9, 2]}, {"end": "2026-01-01", "start": "2026-02-01"}, {"image": "javascript:x"}):
            with self.assertRaises(ValueError):
                validate({**good, **patch_}, {"s"})


class TextTests(TestCase):
    def test_dates_in_ukrainian_english_and_numeric(self):
        text = "Реєстрація до 15 січня 2027 року. Final: March 3, 2027. Етап 01.04.2027"
        self.assertEqual(dates_in(text), ["2027-01-15", "2027-03-03", "2027-04-01"])

    def test_grades_and_topics(self):
        self.assertEqual(grades_in("для учнів 8–11 класів"), [8, 11])
        self.assertIn("Штучний інтелект", topics_for("AI hackathon"))
        self.assertIn("Математика", topics_for("Олімпіада з математики"))

    def test_youtube_links_accept_only_video_and_playlist_hosts(self):
        expected = "https://www.youtube.com/watch?v=OvKCESUCWII"
        self.assertEqual(youtube_link("https://youtu.be/OvKCESUCWII?t=50"), expected)
        self.assertIsNone(youtube_link("https://youtube.com.example/watch?v=OvKCESUCWII"))


class ApiTests(TestCase):
    source = {"id": "x", "name": "X", "scope": "global"}

    def ctx(self):
        return Context(Offline(), TODAY)

    def test_devpost_date_ranges(self):
        self.assertEqual(devpost_dates("Nov 11, 2026 - Jan 11, 2027"), ("2026-11-11", "2027-01-11"))
        self.assertEqual(devpost_dates("Oct 27 - Dec 22, 2026"), ("2026-10-27", "2026-12-22"))
        self.assertEqual(devpost_dates("Dec 01 - 31, 2026"), ("2026-12-01", "2026-12-31"))
        self.assertEqual(devpost_dates("Dec 20 - Jan 05, 2027"), ("2026-12-20", "2027-01-05"))

    def test_devpost_rows(self):
        item = {"id": 1, "title": "AI for Good", "url": "https://ai.devpost.com/", "open_state": "open",
                "submission_period_dates": "Nov 01 - Dec 22, 2026", "displayed_location": {"location": "Online"},
                "themes": [{"name": "Machine Learning/AI"}], "prize_amount": "$<span>10,000</span>",
                "thumbnail_url": "//cdn.example/x.png", "organization_name": "Org"}
        rows = parse_devpost([item, {**item, "id": 2, "invite_only": True},
                              {**item, "id": 3, "submission_period_dates": "Nov 01 - Dec 01, 2026"},
                              {**item, "id": 4, "title": "2026-2027 Fall ESE Senior Design"},
                              {**item, "id": 5, "title": "CIS 4000 Final Project"},
                              {**item, "id": 6, "displayed_location": {"location": "Boston, MA"}},
                              {**item, "id": 7, "title": "Kyiv AI Hack", "displayed_location": {"location": "Kyiv, Ukraine"}}],
                             self.source, self.ctx())
        self.assertEqual([r["id"] for r in rows], ["devpost-1", "devpost-7"])  # in-person abroad is dropped
        row = rows[0]
        self.assertEqual((row["audience"], rows[1]["format"]), ("adult", "offline"))
        self.assertIn("18+", row["eligibility"])
        self.assertIn("штучний інтелект", row["description"])
        teen = parse_devpost([{**item, "title": "High School Hacks 2027"}], self.source, self.ctx())[0]
        self.assertEqual(teen["audience"], "school")
        self.assertEqual(parse_devpost([{**item, "organization_name": "university of pennsylvania"}], self.source, self.ctx())[0]["organizer"],
                         "University of Pennsylvania")
        self.assertEqual((row["type"], row["deadline"], row["format"], row["prize"]), ("hackathon", "2026-12-22", "online", "$10,000"))
        self.assertEqual(row["image"], "https://cdn.example/x.png")
        self.assertIn("Штучний інтелект", row["tags"])

    def test_codeforces_upcoming_only(self):
        rows = parse_codeforces([{"id": 9, "name": "Codeforces Round (Div. 2)", "phase": "BEFORE", "startTimeSeconds": 1797258900, "durationSeconds": 7200},
                                 {"id": 8, "name": "Old", "phase": "FINISHED", "startTimeSeconds": 1}], self.source, self.ctx())
        self.assertEqual([r["id"] for r in rows], ["codeforces-9"])
        self.assertEqual(rows[0]["level"], "Середній")

    def test_mlh_embedded_events(self):
        html = ('<script>x = [{"id":"a1","slug":"hack-x","name":"HackX","startsAt":"2027-01-08T22:00:00Z",'
                '"endsAt":"2027-01-10T20:00:00Z","formatType":"hybrid","location":"London, Ontario",'
                '"websiteUrl":"https:\\/\\/hackx.org\\/"},{"id":"c3","slug":"far","name":"Far","startsAt":"2027-01-08T22:00:00Z",'
                '"endsAt":"2027-01-10T20:00:00Z","formatType":"physical","location":"Austin, TX","websiteUrl":"https://far.org"},{"id":"b2","slug":"old","name":"Old","startsAt":"2026-01-01T00:00:00Z",'
                '"endsAt":"2026-01-02T00:00:00Z","websiteUrl":"https://old.org"}]</script>')
        rows = parse_mlh(html, self.source, self.ctx())
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["url"], rows[0]["format"], rows[0]["location"], rows[0]["audience"]),
                         ("https://hackx.org/", "hybrid", "London, Ontario", "student"))
        self.assertEqual(mlh_season("2026-12-07"), 2027)
        self.assertEqual(mlh_season("2027-03-01"), 2027)

    def test_openedx_keeps_enrollable_public_courses(self):
        courses = [{"id": "course-v1:P+PY+2026", "name": "Основи Python", "org": "Prometheus", "start": "2026-01-01T00:00:00Z",
                    "end": None, "enrollment_end": None, "short_description": "Програмування для початківців",
                    "media": {"image": {"large": "https://lms.example/img.png"}}},
                   {"id": "course-v1:P+OLD+2020", "name": "Old", "end": "2021-01-01T00:00:00Z"},
                   {"id": "course-v1:P+H+2026", "name": "Hidden", "hidden": True}]
        source = {"id": "prometheus", "name": "Prometheus", "freeCourses": True}
        rows = parse_openedx(courses, source, self.ctx(), "https://lms.example")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["url"], "https://lms.example/courses/course-v1:P+PY+2026/about")
        self.assertEqual((row["cost"], row["language"], row["state"]), ("free", "Українська", "ongoing"))
        self.assertIn("Програмування", row["tags"])


class ExtractTests(TestCase):
    source = {"id": "man", "name": "МАН", "url": "https://man.gov.ua/contests"}

    def page(self, text, heading="Всеукраїнський конкурс з математики", links=()):
        return Page("https://man.gov.ua/news/1", text, list(links), heading)

    def test_open_free_competition_is_published(self):
        text = ("Запрошуємо учнів 8–11 класів. Участь безкоштовна. Реєстрацію відкрито. "
                "Реєстрація триває до 25 грудня 2026 року. Етап відбудеться онлайн.")
        page = self.page(text, links=[("https://forms.gle/abc", "Зареєструватися")])
        record = analyze(Context(Offline(), TODAY), self.source, page)
        self.assertEqual((record["deadline"], record["registration"], record["cost"], record["grades"]),
                         ("2026-12-25", "https://forms.gle/abc", "free", [8, 11]))
        self.assertEqual(record["type"], "contest")
        self.assertEqual(record["via"], "auto")

    def test_results_and_past_events_are_rejected(self):
        ctx = Context(Offline(), TODAY)
        self.assertIsNone(analyze(ctx, self.source, self.page("Учні 9 класів. До 1 грудня 2026 року.", "Результати конкурсу з математики")))
        self.assertIsNone(analyze(ctx, self.source, self.page("Учні 9 класів. Реєстрація до 1 грудня 2026 року.")))
        self.assertIsNone(analyze(ctx, self.source, self.page("Без дат і без деталей для учнів.")))

    def test_news_for_teachers_reports_and_publication_dates_are_rejected(self):
        ctx = Context(Offline(), TODAY)
        open_text = "Запрошуємо учнів 9 класів. Реєстрація триває до 25 грудня 2026 року."
        self.assertIsNone(analyze(ctx, self.source, self.page(open_text, "Підготовка учасників конкурсу «Учитель року»")))
        self.assertIsNone(analyze(ctx, self.source, self.page(open_text, "250 старшокласників відвідали літню школу")))
        self.assertIsNone(analyze(ctx, self.source, self.page(open_text, "Олімпіади")))
        # The only date is today's: that is the publication date, not the event.
        self.assertIsNone(analyze(ctx, self.source, self.page("7 грудня 2026. Учні 9 класів, долучайтеся.")))

    def test_ai_reader_used_when_heuristics_are_unsure(self):
        class FakeAI:
            calls = 0

            def extract(self, url, title, text, today):
                self.calls += 1
                return {"is_opportunity": True, "type": "hackathon", "title": "Hack School 2027", "summary": "Хакатон для школярів.",
                        "audience": "school", "grade_min": 9, "grade_max": 11, "format": "offline", "location": "Київ",
                        "cost": "free", "deadline": "2027-01-20", "start": "2027-02-01", "end": "2027-02-02",
                        "registration_url": "https://forms.gle/x", "topics": ["Програмування"], "ongoing": False}

        ai = FakeAI()
        ctx = Context(Offline(), TODAY, llm=ai)
        record = analyze(ctx, self.source, self.page("Подробиці згодом. 1 лютого 2027", "Шкільний хакатон Hack School"))
        self.assertEqual(ai.calls, 1)
        self.assertEqual((record["via"], record["type"], record["location"], record["grades"]), ("ai", "hackathon", "Київ", [9, 11]))

    def test_kind_detection(self):
        self.assertEqual(kind_of("Онлайн-хакатон для школярів"), "hackathon")
        self.assertEqual(kind_of("Вебінар з підготовки до НМТ"), "webinar")
        self.assertEqual(kind_of("Літня школа програмування"), "course")
        self.assertEqual(kind_of("Олімпіада з хімії"), "olympiad")


class RefresherTests(TestCase):
    def setUp(self):
        self.by_id = {o["id"]: o for o in read(DATA / "editorial.json")}

    def test_refreshers_read_dates_and_fail_on_missing_evidence(self):
        cases = [
            ("man", "ekopohliad-2027", "Дати проведення: 1 жовтня 2026 - 28 березня 2027 Вік: 1–11 класи", "start", "2026-10-01"),
            ("nss", "nss-space-settlement-2027", "ISDC 2027 up to 12th grade Submissions open each December with a deadline of February 15", "deadline", "2027-02-15"),
            ("uoi", "uoai-2027", "сезону 2027, реєстрацію на I етап завершено 11 листопада 2026 року", "deadline", "2026-11-11"),
            ("bober", "bober-2026", "Бобер-2026: конкурс 9–20 листопада 2026 року", "end", "2026-11-20"),
        ]
        for refresher, record, content, field, value in cases:
            with self.subTest(refresher=refresher):
                self.assertEqual(REFRESHERS[refresher](Page("", content), self.by_id[record])[field], value)
                with self.assertRaises(Review):
                    REFRESHERS[refresher](Page("", "maintenance"), self.by_id[record])

    def test_waterloo_international_deadline(self):
        item = self.by_id["waterloo-pcf-2027"]
        section = ("Important dates Contest dates: Outside North and South America: Wednesday, February 24, 2027 and Thursday, February 25, 2027 "
                   "Ordering deadline: in India – Wednesday, January 27, 2027 outside of Canada and India – Tuesday, "
                   "February 2, 2027 in Canada – Tuesday, February 9, 2027 Contest overview")
        self.assertEqual(REFRESHERS["waterloo"](Page(item["url"], section), item), {"start": "2027-02-24", "end": "2027-02-25", "deadline": "2027-02-02"})


class FeedAndRunTests(TestCase):
    def test_feed_parsing_rss_and_atom(self):
        link = "https://man.gov.ua/news/olimpiada"
        rss = f"<rss><channel><item><title>Олімпіада</title><link>{link}</link></item></channel></rss>"
        atom = f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Олімпіада</title><link href="{link}"/></entry></feed>'
        self.assertEqual(parse_feed(rss), [(link, "Олімпіада", "")])
        self.assertEqual(parse_feed(atom), parse_feed(rss))

    def test_html_parser_skips_scripts_and_reads_og_image(self):
        parser = Html()
        parser.feed('<meta property="og:image" content="/i.png"><script>x</script><a href="/a">A <b>b</b></a>')
        self.assertEqual((parser.chunks, parser.links, parser.image), (["A ", "b"], [("/a", "A b")], "/i.png"))

    def test_failed_source_keeps_recent_discoveries(self):
        sources = [{"id": "devpost", "name": "Devpost", "url": "https://devpost.com", "collect": [{"type": "devpost"}]}]
        old = {"id": "devpost-1", "title": "Old Hack", "url": "https://h.devpost.com", "source": "devpost", "discovered": True,
               "checked": "2026-12-05", "type": "hackathon"}
        rows, _ = build(sources, [], {"opportunities": [old]}, Context(Offline(), TODAY))
        self.assertEqual([r["id"] for r in rows], ["devpost-1"])
        self.assertEqual(sources[0]["state"], "error")
        rows, _ = build(sources, [], {"opportunities": [{**old, "checked": "2026-11-01"}]}, Context(Offline(), TODAY))
        self.assertEqual(rows, [])

    def test_ai_cache_avoids_repeat_requests(self):
        from collector import llm

        try:
            import google.genai  # noqa: F401
        except ImportError:
            self.skipTest("google-genai is not installed")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cache.json"
            extractor = llm.Extractor(path, interval=0, api_key="test")

            class Response:
                candidates = [type("Candidate", (), {"finish_reason": type("Reason", (), {"name": "STOP"})()})()]
                text = json.dumps({"is_opportunity": False})

            with patch.object(extractor.client.models, "generate_content", return_value=Response()) as create:
                self.assertEqual(extractor.extract("https://a.org", "T", "body", TODAY), {"is_opportunity": False})
                self.assertEqual(extractor.extract("https://a.org", "T", "body", TODAY), {"is_opportunity": False})
                self.assertEqual(create.call_count, 1)
            extractor.save(TODAY)
            self.assertEqual(len(json.loads(path.read_text(encoding="utf-8"))), 1)

            # An exhausted free-tier quota stops further requests for the rest of the run.
            from google.genai import errors
            quota = errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
            with patch.object(extractor.client.models, "generate_content", side_effect=quota) as create:
                self.assertIsNone(extractor.extract("https://b.org", "T", "body", TODAY))
                self.assertIsNone(extractor.extract("https://c.org", "T", "body", TODAY))
                self.assertEqual(create.call_count, 1)
