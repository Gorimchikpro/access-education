"""Source plugins.

Every entry in data/sources.json may list collectors under `collect`, for example
`"collect": [{"type": "devpost"}, {"type": "announcements"}]`. Each collector type maps to a
function registered here with `@plugin(name)`. A plugin receives the run context, the source
and its options, and returns `(records, candidates)`:

* records are catalog rows (they are normalised and validated by the runner);
* candidates are links worth a human look, saved to data/candidates.json.
"""
from dataclasses import dataclass, field

from ..model import make_id as make_record_id

PLUGINS = {}


def plugin(name):
    def register(fn):
        PLUGINS[name] = fn
        return fn
    return register


class Skip(ValueError):
    """The plugin cannot run (for example a missing API key). Not counted as an error."""


@dataclass
class Context:
    fetch: object
    today: str
    known: set = field(default_factory=set)
    llm: object = None
    trusted_hosts: set = field(default_factory=set)


def base(source, url, ctx, record_id, **fields):
    """Common fields of a discovered record."""
    row = {"id": record_id, "organizer": source["name"], "url": url, "source": source["id"],
           "checked": ctx.today, "added": ctx.today, "discovered": True,
           "scope": source.get("scope", "national")}
    if source.get("regions"):
        row["regions"] = source["regions"]
    row.update(fields)
    return row


def collectors(source):
    """Normalised list of (type, options) for a source."""
    result = []
    for entry in source.get("collect", []):
        entry = {"type": entry} if isinstance(entry, str) else dict(entry)
        result.append((entry.pop("type"), entry))
    return result


from . import api, courses, feeds, ukraine  # noqa: E402,F401  (register plugins)
