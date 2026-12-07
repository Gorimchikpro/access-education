"""Build the catalog. Run with `python -m collector` (see --help)."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from urllib.parse import urlsplit
import re
from zoneinfo import ZoneInfo

from pypdf.errors import PdfReadError

from .llm import Extractor
from .model import Invalid, last_day, normalize, validate
from .net import Fetcher
from .pinned import PDF_LINKS, REFRESHERS, Review
from .sources import PLUGINS, Context, Skip, collectors
from .text import host_of

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CATALOG = ROOT / "public" / "catalog.json"
CANDIDATES = DATA / "candidates.json"
AI_CACHE = DATA / "ai-cache.json"
KEEP_CLOSED_DAYS = 30
KEEP_STALE_DAYS = 10
FAILURES = (OSError, ValueError, PdfReadError, KeyError, TypeError)


def read(path, default=None):
    if default is not None and not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data, compact=False):
    content = json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact else json.dumps(data, ensure_ascii=False, indent=2)
    with NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent, prefix=f".{path.name}-", suffix=".tmp", delete=False) as handle:
        handle.write(content + "\n")
    Path(handle.name).replace(path)


def site_of(url):
    """The registrable domain: courses.prometheus.org.ua and prometheus.org.ua are one site."""
    labels = (urlsplit(url).hostname or "").split(".")
    keep = 3 if len(labels) > 2 and labels[-2] in {"org", "com", "gov", "edu", "net", "in", "co", "ac"} else 2
    return ".".join(labels[-keep:])


def identity(o):
    parts = urlsplit(o["url"])
    title = re.sub(r"[^\w]+", " ", o["title"].casefold()).strip()
    if o.get("type") == "course" and not (o.get("start") or o.get("deadline")):
        # A self-paced course listed both on a provider's landing page and on its course platform.
        return title, site_of(o["url"])
    return title, o.get("start") or o.get("deadline") or (parts.hostname or "").removeprefix("www.") + parts.path.rstrip("/")


def richness(o):
    return (not o.get("discovered"), o.get("via") != "auto", len(o))


def merge(rows):
    """Drop duplicates (same title and date, same page, or same ID), keeping the richest record."""
    by_id, by_identity, by_page = {}, {}, set()
    for o in sorted(rows, key=richness, reverse=True):
        key = identity(o)
        parts = urlsplit(o["url"])
        page = ((parts.hostname or "").removeprefix("www."), parts.path.rstrip("/"), parts.query)
        # A discovered record for a page that a curated record already describes adds nothing.
        if o["id"] in by_id or key in by_identity or (o.get("discovered") and page in by_page):
            continue
        by_id[o["id"]] = by_identity[key] = o
        if not o.get("discovered"):
            by_page.add(page)
    return list(by_id.values())


def finalize(rows, sources, today, previous_added):
    source_ids = {s["id"] for s in sources}
    audience = {s["id"]: s.get("audience") for s in sources}
    cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_CLOSED_DAYS)).isoformat()
    result = []
    for raw in rows:
        try:
            o = validate(normalize(raw, audience.get(raw.get("source"))), source_ids)
        except (Invalid, ValueError) as exc:
            if not raw.get("discovered"):
                raise
            logging.warning("dropped invalid record: %s", exc)
            continue
        end = last_day(o)
        if end and end < cutoff:
            continue
        if o["id"] in previous_added:
            o["added"] = min(previous_added[o["id"]], o["added"])
        result.append(o)
    return merge(result)


def refresh_curated(ctx, source, rows):
    """Re-read organiser pages for curated records that opt in with `refresh`."""
    updated, outcomes = {}, []
    for row in rows:
        name = row.get("refresh")
        if not name:
            continue
        refresher = REFRESHERS[name]
        try:
            pdf = urlsplit(row["url"]).path.lower().endswith(".pdf")
            page = ctx.fetch.get(row["url"], pdf=pdf)
            if name in PDF_LINKS:
                pattern = PDF_LINKS[name](row)
                link = next((url for url, _ in page.links if re.search(pattern, urlsplit(url).path, re.I)), None)
                if not link:
                    raise Review("season regulation link not present")
                page = ctx.fetch.get(link, pdf=True)
            updated[row["id"]] = {**row, **refresher(page, row), "checked": ctx.today}
            outcomes.append("ok")
        except FAILURES as exc:
            outcomes.append("review" if isinstance(exc, Review) else "error")
            logging.info("%s %s: %s", source["id"], row["id"], exc)
    return updated, outcomes


def collect_source(ctx, source, curated):
    started = monotonic()
    records, candidates = {}, []
    updated, outcomes = refresh_curated(ctx, source, curated)
    for kind, options in collectors(source):
        try:
            found, pending = PLUGINS[kind](ctx, source, options)
            for row in found:
                records[row["id"]] = row
            candidates.extend(pending)
            outcomes.append("ok")
        except Skip as exc:
            outcomes.append("disabled")
            logging.info("%s %s: %s", source["id"], kind, exc)
        except FAILURES as exc:
            outcomes.append("review" if isinstance(exc, Review) else "error")
            logging.warning("%s %s: %s", source["id"], kind, exc)
    state = None
    if outcomes:
        good = outcomes.count("ok")
        state = ("ok" if good == len(outcomes) else "partial" if good else
                 "error" if "error" in outcomes else "disabled" if "disabled" in outcomes else "review")
    logging.info("%-22s %-8s %4d records %5.1fs", source["id"], state or "manual", len(records), monotonic() - started)
    return updated, records, candidates, state


def build(sources, curated, previous, ctx, selected=None, workers=8):
    prior = {o["id"]: o for o in previous.get("opportunities", [])}
    prior_sources = {s["id"]: s for s in previous.get("sources", [])}
    by_source = {}
    for row in curated:
        by_source.setdefault(row["source"], []).append(row)
    running = [s for s in sources if (not selected or s["id"] == selected) and (collectors(s) or any(r.get("refresh") for r in by_source.get(s["id"], [])))]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = dict(zip((s["id"] for s in running), pool.map(lambda s: collect_source(ctx, s, by_source.get(s["id"], [])), running)))

    rows, candidates = [], []
    stale_cutoff = (date.fromisoformat(ctx.today) - timedelta(days=KEEP_STALE_DAYS)).isoformat()
    for source in sources:
        old = prior_sources.get(source["id"], {})
        for field in ("state", "updated", "attempt"):
            if field in old:
                source[field] = old[field]
        own_curated = by_source.get(source["id"], [])
        if source["id"] not in results:
            rows.extend(own_curated)
            rows.extend(o for o in prior.values() if o["source"] == source["id"] and o.get("discovered"))
            continue
        updated, records, pending, state = results[source["id"]]
        source["attempt"] = ctx.today
        if state:
            source["state"] = state
        if state in {"ok", "partial"}:
            source["updated"] = ctx.today
        for row in own_curated:
            if row["id"] in updated:
                rows.append(updated[row["id"]])
            elif row["id"] in prior and prior[row["id"]]["checked"] > row["checked"]:
                rows.append({**row, **{k: prior[row["id"]][k] for k in ("start", "end", "deadline", "opens", "checked") if k in prior[row["id"]]}})
            else:
                rows.append(row)
        rows.extend(records.values())
        if state in {"error", "review"} and not records:
            # Keep recent discoveries of a source that failed today, so one bad night does not empty it.
            rows.extend(o for o in prior.values() if o["source"] == source["id"] and o.get("discovered")
                        and o["id"] not in records and o["checked"] >= stale_cutoff)
        candidates.extend(pending)
    return rows, candidates


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Rebuild from curated records and the previous catalog without network access")
    parser.add_argument("--source", help="Run a single source by ID")
    parser.add_argument("--no-write", action="store_true", help="Collect and validate without writing files")
    parser.add_argument("--log-file", type=Path, help="Also write a rotating log file")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    if args.log_file:
        args.log_file.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(args.log_file, maxBytes=500_000, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(handler)

    sources = read(DATA / "sources.json")
    if args.source and not any(s["id"] == args.source for s in sources):
        parser.error("unknown source ID")
    curated = read(DATA / "editorial.json")
    previous = read(CATALOG, {})
    today = datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()
    previous_added = {o["id"]: o["added"] for o in previous.get("opportunities", [])}

    llm = None
    candidates = None
    if args.offline:
        rows = curated + [o for o in previous.get("opportunities", []) if o.get("discovered")]
    else:
        llm = Extractor.from_env(AI_CACHE)
        # Only curated pages are skipped; discovered pages are re-read so their facts stay current.
        known = {o["url"].rstrip("/") for o in curated}
        trusted = {host_of(s["url"]) for s in sources} | {host_of(u) for s in sources for u in s.get("indices", ())}
        ctx = Context(Fetcher(), today, known, llm, trusted)
        rows, candidates = build(sources, curated, previous, ctx, args.source, args.workers)
        if args.source:
            rows += [o for o in previous.get("opportunities", []) if o["source"] != args.source]

    records = finalize(rows, sources, today, previous_added)
    for source in sources:
        source["count"] = sum(o["source"] == source["id"] for o in records)
    records.sort(key=lambda o: (o["type"], o["title"]))

    snapshot = {"generated": today, "opportunities": records, "sources": sources}
    if not args.offline and not args.source and any(s.get("state") in {"ok", "partial"} for s in sources):
        snapshot["refreshed"] = today
        snapshot["updatedAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    else:
        for key in ("refreshed", "updatedAt"):
            if key in previous:
                snapshot[key] = previous[key]

    summary = {}
    for o in records:
        summary[o["type"]] = summary.get(o["type"], 0) + 1
    logging.info("catalog: %d records %s from %d sources", len(records), summary, len(sources))
    if args.no_write:
        return
    write(CATALOG, snapshot, compact=True)
    if candidates is not None:
        visible = {o["url"].rstrip("/") for o in records}
        old = read(CANDIDATES, [])
        if args.source:
            old = [c for c in old if c["source"] != args.source]
        merged = {c["url"]: c for c in old + candidates if c["url"].rstrip("/") not in visible}
        write(CANDIDATES, sorted(merged.values(), key=lambda c: (c["source"], c["url"])))
    if llm:
        llm.save(today)


if __name__ == "__main__":
    main()
