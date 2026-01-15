import feedparser
import httpx
from typing import Optional

from .base import BaseFetcher
from models.proxy import Proxy


class RSSFetcher(BaseFetcher):
    async def fetch_list(self, rss_url: str, proxy: Optional[Proxy] = None) -> list[dict]:
        proxy_url = proxy.url if proxy else None
        try:
            async with httpx.AsyncClient(timeout=15, proxy=proxy_url) as client:
                resp = await client.get(rss_url)
                feed = feedparser.parse(resp.text)
                return [
                    {
                        "url": entry.link,
                        "title": entry.title,
                        "published_at": entry.get("published"),
                        "summary": entry.get("summary", "")
                    }
                    for entry in feed.entries
                ]
        except Exception as e:
            print(f"  RSS fetch error: {e}")
            return []

    async def fetch(self, url: str, proxy: Optional[Proxy] = None) -> tuple[str, bool]:
        return "", False
