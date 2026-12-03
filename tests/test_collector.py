from unittest import TestCase
from pathlib import Path

from collector.adapters import ADAPTERS, Review, discover_man
from collector.http_source import Html, Page
from collector.discovery import discover, pinned_event, youtube_link
from collector.feeds import parse_feed, contest_record
from collector.run import read, validate, refresh

DATA = Path(__file__).resolve().parents[1] / "data"


class CollectorTests(TestCase):
    def setUp(self):
        self.sources = read(DATA / "sources.json")
        self.records = read(DATA / "editorial.json")
        self.by_id = {o["id"]: o for o in self.records}

    def test_seed_and_deduplication(self):
        self.assertEqual(validate(self.records + [self.records[0]], self.sources), self.records)
        with self.assertRaisesRegex(ValueError, "range"):
            validate([{**self.records[0], "age": [17, 8]}], self.sources)

    def test_all_source_specific_extractors(self):
        cases = [
            ("man", "ekopohliad-2027", "Дати проведення: 1 жовтня 2026 - 28 березня 2027 Вік: 1–11 класи", "start", "2026-10-01"),
            ("nenc", "krok-do-znan-2027", "2026/2027 віком від 8 до 17 років (3 - 11 класи) до 3 1 грудня 202 6 року зареєструватись", "deadline", "2026-12-31"),
            ("nss", "nss-space-settlement-2027", "ISDC 2027 up to 12th grade Submissions open each December with a deadline of February 15", "deadline", "2027-02-15"),
            ("prometheus", "cs50", "CS50 доступно постійно безкоштовно мова курсу українська", "state", "ongoing"),
            ("olimpis", "olimpis-ukrainian-2027", "Олімпіс 2027 — Весняна сесія: з 1 до 31 березня 2027 р. Реєстрація учнів відбувається до закінчення конкурсів — 31 березня", "deadline", "2027-03-31"),
            ("code", "hour-of-ai", "The Hour of AI is a collection of free, one-hour activities", "cost", "free"),
            ("uoi", "uoai-2027", "сезону 2027, реєстрацію на I етап завершено 11 листопада 2026 року", "deadline", "2026-11-11"),
            ("bober", "bober-2026", "Бобер-2026: конкурс 9–20 листопада 2026 року", "end", "2026-11-20"),
        ]
        for adapter, record, content, expected_field, expected_value in cases:
            with self.subTest(adapter=adapter):
                self.assertEqual(ADAPTERS[adapter](Page("", content), self.by_id[record])[expected_field], expected_value)
                with self.assertRaises(Review):
                    ADAPTERS[adapter](Page("", "maintenance"), self.by_id[record])

    def test_failed_source_preserves_previous_verified_snapshot(self):
        class Offline:
            def get(self, url):
                raise ConnectionError("offline")

        previous = {"opportunities": [
            {**self.by_id["cs50"], "checked": "2026-12-05"},
            {**self.by_id["hour-of-ai"], "checked": "2026-12-05"},
        ], "sources": [{"id": "code", "updated": "2026-12-05", "state": "ok"}]}
        records, _ = refresh(self.sources, self.records, previous, Offline(), "2026-12-06", "code")
        snapshot = {o["id"]: o for o in records}
        self.assertEqual(snapshot["hour-of-ai"]["checked"], "2026-12-05")
        self.assertEqual(snapshot["cs50"]["checked"], "2026-12-05")
        self.assertEqual(next(s for s in self.sources if s["id"] == "code")["state"], "error")

    def test_discovery_deduplicates_and_queues_for_moderation(self):
        parser = Html()
        parser.feed('<script>ignore</script><a href="/contests/a">Example <b>title</b></a>')
        self.assertEqual(parser.chunks, ["Example ", "title"])
        row = ("https://man.gov.ua/contests/a", parser.links[0][1])
        candidates = list(discover_man(Page("", "", [row, row, ("https://other.example/contests/b", "Other")])))
        self.assertEqual(candidates, [{"url": row[0], "title": "Example title", "source": "man", "status": "pending_review"}])

    def test_subjects_and_windows_from_naurok(self):
        source = next(s for s in self.sources if s["id"] == "naurok")
        content = ("Участь безкоштовна 1 Реєстрація 27.08 - 15.12 2 Олімпіада 15.10 - 15.12 "
                   "Перелік олімпіад Математика 1–11 клас Інформатика 1–11 клас "
                   "Хімія 7–11 клас Правознавство 9,11 клас Громадянська освіта 10 клас Для вчителя")

        class Fetch:
            def get(self, url):
                return Page(url, content, heading="XXIX Всеукраїнська олімпіада (Осінь 2026)")

        records, pending = discover(Fetch(), source, set(), "2026-12-02")
        self.assertFalse(pending)
        self.assertEqual(len(records), 5)
        law = next(r for r in records if r["title"].startswith("Правознавство"))
        self.assertEqual(law["gradeOptions"], [9, 11])
        self.assertEqual(law["deadline"], "2026-12-15")
        self.assertEqual(law["start"], "2026-10-15")

    def test_university_event_dates_reject_missing_source_evidence(self):
        record = self.by_id["knu-coding-2027"]
        text = "Травень 2027 Олімпіада з програмування для школярів та абітурієнтів (онлайн). 01.05"
        self.assertEqual(pinned_event(Page(record["url"], text), record)["start"], "2027-05-01")
        with self.assertRaises(Review):
            pinned_event(Page(record["url"], "У розкладі зміни"), record)

    def test_youtube_links_accept_only_video_and_playlist_hosts(self):
        expected = "https://www.youtube.com/watch?v=OvKCESUCWII"
        self.assertEqual(youtube_link("https://youtu.be/OvKCESUCWII?t=50"), expected)
        self.assertEqual(youtube_link("https://www.youtube-nocookie.com/embed/OvKCESUCWII"), expected)
        self.assertIsNone(youtube_link("https://youtube.com.example/watch?v=OvKCESUCWII"))
        self.assertIsNone(youtube_link("https://www.youtube.com/@cs50"))

    def test_winter_contest_uses_regulation_and_teacher_portal(self):
        source = next(s for s in self.sources if s["id"] == "vseosvita")
        office = "https://vseosvita.ua/olympiad/s61/office"
        regulation_url = "https://fs09.vseosvita.ua/rules.pdf"
        season = source["featured"]
        subjects = ("Українська мова 1—11 класи Завжди безплатно Алгебра 7—11 класи "
                    "Англійська мова 1—11 класи Біологія 7—11 класи Всесвітня історія 6—11 класи "
                    "Географія 6—11 класи Геометрія 7—11 класи Дошкілля дошкільнята 5—6 років "
                    "Інформатика 2—11 класи Історія України 5—11 класи Фізика 7—11 класи Хімія 7—11 класи")

        class Fetch:
            def get(self, url, pdf=False):
                if pdf:
                    return Page(url, "3. Біологія 6—9 класи. 3. Біологія 10—11 класи. Прийом заявок здійснюється в термін з 01 грудня 2026")
                if url == source["url"]:
                    return Page(url, "", [(season, "Зимова олімпіада")])
                return Page(url, "Зима — 2026/2027 Проходження олімпіади: з 1 грудня по 28 лютого "
                            f"Обирай свою олімпіаду(12) {subjects} Переваги олімпіад "
                            "Внесок за одного учасника однієї олімпіади становить 50 грн. Олімпіада з української мови БЕЗПЛАТНА",
                            [(office, "Кабінет олімпіади"), (regulation_url, "Положення про дистанційну олімпіаду")])

        items, _ = discover(Fetch(), source, set(), "2026-12-02")
        biology = next(o for o in items if o["title"].startswith("Біологія"))
        self.assertEqual(biology["registration"], office)
        self.assertEqual(biology["applicationMode"], "school")
        self.assertEqual(biology["gradeOptions"], [6, 7, 8, 9, 10, 11])
        self.assertEqual(biology["end"], "2027-02-28")
        self.assertNotIn("deadline", biology)
        self.assertEqual(next(o["cost"] for o in items if o["title"].startswith("Українська мова")), "free")

    def test_public_feed_requires_explicit_open_registration(self):
        base = "https://man.gov.ua/about/news/olimpiada"
        form = "https://forms.gle/competition-example"
        rss = f"<rss><channel><item><title>Олімпіада з математики</title><link>{base}</link></item></channel></rss>"
        self.assertEqual(parse_feed(rss), [(base, "Олімпіада з математики", "")])
        atom = f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Олімпіада з математики</title><link href="{base}"/></entry></feed>'
        self.assertEqual(parse_feed(atom), parse_feed(rss))
        source = next(s for s in self.sources if s["id"] == "man")

        class Fetch:
            text = "Участь безкоштовна. Реєстрацію відкрито. Реєстрація учнів 8–11 класів триває до 25 грудня 2026 року."

            def get(self, url):
                return Page(url, self.text, [(form, "Подати заявку")], "Олімпіада з математики")

        fetch = Fetch()
        parsed = contest_record(fetch, source, base, "", "2026-12-02", {"forms.gle"})
        self.assertEqual((parsed["deadline"], parsed["registration"]), ("2026-12-25", form))
        fetch.text = fetch.text.replace("Участь безкоштовна. ", "")
        self.assertIsNone(contest_record(fetch, source, base, "", "2026-12-02", {"forms.gle"}))
        fetch.text = "Участь безкоштовна. " + fetch.text
        self.assertIsNone(contest_record(fetch, source, base, "", "2026-12-26", {"forms.gle"}))
        fetch.text = fetch.text.replace("Реєстрацію відкрито.", "Реєстрація відкриється пізніше.")
        self.assertIsNone(contest_record(fetch, source, base, "", "2026-12-02", {"forms.gle"}))

    def test_waterloo_chooses_deadline_for_schools_outside_canada_and_india(self):
        item = self.by_id["waterloo-pcf-2027"]
        section = ("Important dates Contest dates: North and South America: Wednesday, February 24, 2027 "
                   "Outside North and South America: Wednesday, February 24, 2027 and Thursday, February 25, 2027 "
                   "Ordering deadline: in India – Wednesday, January 27, 2027 outside of Canada and India – Tuesday, "
                   "February 2, 2027 in Canada – Tuesday, February 9, 2027 Contest overview")
        dates = ADAPTERS["waterloo"](Page(item["url"], section), item)
        self.assertEqual(dates, {"start": "2027-02-24", "end": "2027-02-25", "deadline": "2027-02-02"})
