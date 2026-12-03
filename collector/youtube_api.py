"""Optional YouTube Data API search using a project owner's GitHub secret."""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .adapters import Review


class NotConfigured(Review):
    pass


def youtube_query(*, phrase=None, channel=None, recent=False):
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise NotConfigured("no YouTube Data API key configured")
    query = {"key": key, "part": "snippet", "type": "video", "maxResults": 18}
    if channel:
        query.update(channelId=channel, order="date")
    if phrase:
        query.update(q=phrase, order="relevance", relevanceLanguage="uk")
    if recent:
        query["publishedAfter"] = (datetime.now(timezone.utc)-timedelta(days=150)).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        request = Request("https://www.googleapis.com/youtube/v3/search?"+urlencode(query), headers={"Accept":"application/json"})
        with urlopen(request, timeout=12) as response:
            data = json.loads(response.read(2_000_000))
    except (URLError, ValueError) as exc:
        # Avoid logging a URL carrying the key.
        raise Review(f"YouTube Data API request failed ({getattr(exc, 'code', type(exc).__name__)})") from None
    videos = []
    for item in data.get("items", []):
        video = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        if video and snippet.get("title"):
            videos.append(("https://www.youtube.com/watch?v="+video, snippet["title"],
                           snippet.get("description", ""), snippet.get("channelId")))
    return videos
