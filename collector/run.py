"""Build and refresh the static catalog. Run with python -m collector.run."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from pypdf.errors import PdfReadError
import re

from .adapters import ADAPTERS, Review
from .discovery import PINNED_EVENTS, discover, pin_course, pinned_event, youtube_link
from .http_source import Fetcher
from .feeds import host_of, monitor, search_youtube, youtube_feed
from .youtube_api import NotConfigured

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CATALOG = ROOT / "public" / "catalog.json"
CANDIDATES = DATA / "candidates.json"
CATEGORIES = {"olympiad", "tech", "science", "creative", "finance", "program", "international", "initiative"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                           prefix=f".{path.name}-", suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
        handle.write(content)
    try:
        for attempt in range(8):
            try:
                temp.replace(path)
                return
            except PermissionError:
                if attempt == 7:
                    raise
                sleep(0.2 * (attempt + 1))
    finally:
        temp.unlink(missing_ok=True)


def canonical(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("catalog URLs must be public HTTPS links")
    return parts.hostname.removeprefix("www."), parts.path.rstrip("/"), parts.query


def validate(records, sources):
    source_ids = {s["id"] for s in sources}
    by_id, identity = {}, set()
    for o in records:
        for key in ("id", "title", "organizer", "description", "url", "source", "checked", "added", "scope", "category", "tags"):
            if not o.get(key) and (key != "tags" or o.get(key) != []):
                raise ValueError(f"missing {key}")
        if o["source"] not in source_ids or o["category"] not in CATEGORIES or not re.fullmatch(r"[a-z0-9-]+", o["id"]):
            raise ValueError(f'invalid source, category or ID: {o["id"]}')
        if o["scope"] not in {"regional", "national", "global"}:
            raise ValueError("unsupported scope")
        for field, allowed in (("format", {"online", "offline", "hybrid"}), ("cost", {"free", "paid"}), ("state", {"open", "closed", "ongoing", "upcoming"})):
            if field in o and o[field] not in allowed:
                raise ValueError(f"invalid {field}")
        if "applicationMode" in o and o["applicationMode"] not in {"individual", "team", "school", "either"}:
            raise ValueError("invalid application mode")
        for field in ("tags", "skills", "goals", "regions", "stages", "applicationSteps"):
            if field in o and (not isinstance(o[field], list) or any(not isinstance(x, str) or not x.strip() for x in o[field])):
                raise ValueError(f"invalid {field}")
        for field, maximum in (("age", 99), ("grades", 12)):
            if field in o:
                bounds = o[field]
                if not isinstance(bounds, list) or len(bounds) != 2 or not all(type(n) is int for n in bounds) or not 1 <= bounds[0] <= bounds[1] <= maximum:
                    raise ValueError(f"invalid {field} range")
        for key in ("checked", "added", "deadline", "opens", "start", "end"):
            if key in o and date.fromisoformat(o[key]).isoformat() != o[key]:
                raise ValueError(f'invalid {key}: {o["id"]}')
        if (o.get("end", "9999") < o.get("start", "") or
                o.get("deadline", "9999") < o.get("opens", "")):
            raise ValueError(f'inverted dates: {o["id"]}')
        if o.get("registration"):
            canonical(o["registration"])
        if "kind" in o and o["kind"] not in {"course", "olympiad", "other"}:
            raise ValueError("invalid resource kind")
        if o.get("activity") not in {None, "hackathon", "webinar"}:
            raise ValueError("invalid activity type")
        if "gradeOptions" in o and (not isinstance(o["gradeOptions"], list) or not o["gradeOptions"] or any(type(n) is not int or not 1 <= n <= 12 for n in o["gradeOptions"])):
            raise ValueError("invalid grade options")
        if o.get("video") and not youtube_link(o["video"]):
            raise ValueError("invalid YouTube resource")
        fingerprint = (canonical(o["url"]), " ".join(o["title"].casefold().split()), o.get("start", o.get("deadline")))
        if o["id"] in by_id and by_id[o["id"]] != o:
            raise ValueError(f'conflicting ID: {o["id"]}')
        if fingerprint not in identity:
            identity.add(fingerprint)
            by_id[o["id"]] = o
    return list(by_id.values())


def refresh(sources, records, previous, fetch, as_of, selected):
    prior_records = {o["id"]: o for o in previous.get("opportunities", [])}
    prior_sources = {s["id"]: s for s in previous.get("sources", [])}
    result = {o["id"]: o.copy() for o in records}
    enabled = {s["id"] for s in sources if s.get("discovery") or s.get("monitor") or s.get("youtube")}
    for old in prior_records.values():
        if old.get("discovered") and old["source"] in enabled and old["id"] not in result:
            result[old["id"]] = old
    if selected:
        for row in records:
            old = prior_records.get(row["id"])
            if row["source"] != selected and old and old["checked"] >= row["checked"]:
                result[row["id"]] = old

    for source in sources:
        old = prior_sources.get(source["id"], {})
        for field in ("state", "updated", "attempt"):
            if field in old:
                source[field] = old[field]
    known = {o["url"].rstrip("/") for o in records} | {o["video"] for o in records if o.get("video")}
    trusted = {host_of(s["url"]) for s in sources if not s.get("youtube")}
    running = [s for s in sources if (not selected or selected == s["id"]) and any(
        s.get(key) for key in ("adapter", "discovery", "check_courses", "monitor", "youtube", "youtubeSearch")
    )]
    concurrently = selected is None and isinstance(fetch, Fetcher)

    def check(source):
        client = Fetcher() if concurrently else fetch
        results, candidates, outcomes = {}, [], []
        source["attempt"] = as_of

        for row in records:
            if row["source"] != source["id"]:
                continue
            adapter = ADAPTERS.get(source.get("adapter"))
            if row.get("kind") == "course" and source.get("check_courses"):
                adapter = pin_course
            if row["id"] in PINNED_EVENTS:
                adapter = pinned_event
            if not adapter or (adapter.__name__ in ("man", "nenc") and row["id"] not in {"ekopohliad-2027", "krok-do-znan-2027"}):
                continue
            try:
                if adapter is pinned_event and urlsplit(row["url"]).path.lower().endswith(".pdf"):
                    page = client.get(row["url"], pdf=True)
                else:
                    page = client.get(row["url"])
                if adapter.__name__ == "nenc":
                    regulation = next((url for url, _ in page.links if urlsplit(url).hostname == "nenc.gov.ua"
                                       and urlsplit(url).path.lower().endswith("krok_do_znan2027.pdf")), None)
                    if not regulation:
                        raise Review("season regulation link not present")
                    page = client.get(regulation, pdf=True)
                candidate = {**row, **adapter(page, row), "checked": as_of}
                validate([candidate], sources)
                results[row["id"]] = candidate
                outcomes.append("ok")
            except (OSError, ValueError, PdfReadError) as exc:
                outcome = "review" if isinstance(exc, Review) else "error"
                outcomes.append(outcome)
                prior = prior_records.get(row["id"])
                if prior and prior["checked"] >= row["checked"]:
                    results[row["id"]] = prior
                logging.warning("%s %s: %s", source["id"], outcome, exc)

        checks = []
        if source.get("discovery"):
            checks.append(("discovery", lambda: discover(client, source, known, as_of)))
        if source.get("monitor"):
            checks.append(("public feeds", lambda: monitor(client, source, known | {r["url"] for r in results.values()}, as_of)))
        if source.get("youtube"):
            checks.append(("YouTube RSS", lambda: youtube_feed(client, source, known, as_of, trusted)))
        if source.get("youtubeSearch"):
            checks.append(("YouTube search", lambda: search_youtube(source, known, trusted, as_of)))
        for label, collect in checks:
            try:
                found, pending = collect()
                for item in validate(found, sources):
                    if item["id"] in prior_records:
                        item["added"] = prior_records[item["id"]]["added"]
                    results[item["id"]] = item
                candidates.extend(pending)
                outcomes.append("ok")
            except NotConfigured as exc:
                outcomes.append("disabled")
                logging.info("%s: %s", source["id"], exc)
            except (OSError, ValueError, PdfReadError) as exc:
                outcomes.append("review" if isinstance(exc, Review) else "error")
                logging.warning("%s %s: %s", source["id"], label, exc)

        if outcomes:
            good = outcomes.count("ok")
            source["state"] = ("ok" if good == len(outcomes) else "partial" if good
                               else "error" if "error" in outcomes else "disabled" if "disabled" in outcomes else "review")
            if good:
                source["updated"] = as_of
            logging.info("%s: %s (%d resource updates)", source["id"], source["state"], len(results))
        return results, candidates

    candidates = []
    if concurrently:
        with ThreadPoolExecutor(max_workers=6) as workers:
            for updated, pending in workers.map(check, running):
                result.update(updated)
                candidates.extend(pending)
    else:
        for source in running:
            updated, pending = check(source)
            result.update(updated)
            candidates.extend(pending)
    return validate(list(result.values()), sources), candidates


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Rebuild from manually reviewed records")
    parser.add_argument("--source", help="Run a single source")
    parser.add_argument("--import-reviewed", type=Path, help="Import a JSON array of verified records")
    parser.add_argument("--no-write", action="store_true", help="Validate and log without writing files")
    parser.add_argument("--log-file", type=Path, help="Also write a rotating log file")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    if args.log_file:
        args.log_file.parent.mkdir(parents=True, exist_ok=True)
        log = RotatingFileHandler(args.log_file, maxBytes=250_000, backupCount=2, encoding="utf-8")
        log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(log)
    source_file = DATA / "sources.json"
    editorial = DATA / "editorial.json"
    sources = read(source_file)
    if args.source and not any(s["id"] == args.source for s in sources):
        parser.error("unknown source ID")
    records = read(editorial)
    if args.import_reviewed:
        incoming = read(args.import_reviewed)
        if not isinstance(incoming, list) or any(record.get("status") == "pending_review" for record in incoming):
            parser.error("import requires a reviewed array in catalog schema")
        records = validate(records + incoming, sources)
    records = validate(records, sources)
    candidates = None
    if not args.offline:
        previous = read(CATALOG) if CATALOG.exists() else {}
        as_of = datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()
        records, candidates = refresh(sources, records, previous, Fetcher(), as_of, args.source)
    for source in sources:
        source["count"] = sum(o["source"] == source["id"] for o in records)
    free_course_sources = {source["id"] for source in sources if source.get("freeCoursePolicy")}
    for row in records:
        if row.get("kind") == "course" and row["source"] in free_course_sources:
            row.setdefault("cost", "free")
    if not args.no_write:
        if args.import_reviewed:
            chosen = {o["id"] for o in incoming}
            original = read(editorial)
            write(editorial, validate(original + [o for o in incoming if o["id"] in chosen], sources))
        snapshot = {"opportunities": records, "sources": sources}
        complete_refresh = not args.offline and not args.source and any(
            source.get("state") in {"ok", "partial"} for source in sources)
        if complete_refresh:
            completed = datetime.now(timezone.utc)
            snapshot["refreshed"] = completed.astimezone(ZoneInfo("Europe/Kyiv")).date().isoformat()
            snapshot["updatedAt"] = completed.isoformat(timespec="seconds")
        elif not args.offline:
            if not args.source:
                logging.warning("No source could be refreshed; preserving the previous update timestamp")
            for key in ("refreshed", "updatedAt"):
                if key in previous:
                    snapshot[key] = previous[key]
        write(CATALOG, snapshot)
        if candidates is not None:
            previous_candidates = read(CANDIDATES) if CANDIDATES.exists() else []
            if args.source:
                previous_candidates = [item for item in previous_candidates if item["source"] != args.source]
            else:
                failed = {s["id"] for s in sources if s.get("state") != "ok"}
                previous_candidates = [item for item in previous_candidates if item["source"] in failed]
            visible = {o["url"].rstrip("/") for o in records}
            by_url = {item["url"]: item for item in previous_candidates + candidates if item["url"].rstrip("/") not in visible}
            write(CANDIDATES, list(by_url.values()))
    logging.info("%s catalog records, %s official sources", len(records), len(sources))


if __name__ == "__main__":
    main()
