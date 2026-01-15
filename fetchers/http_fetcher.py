from typing import Optional

import httpx
from models.proxy import Proxy

from .base import BaseFetcher

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


class HttpFetcher(BaseFetcher):
    async def fetch(self, url: str, proxy: Optional[Proxy] = None) -> tuple[str, bool]:
        proxy_url = proxy.url if proxy else None
        try:
            async with httpx.AsyncClient(timeout=15, headers=HEADERS, proxy=proxy_url) as client:
                resp = await client.get(url, follow_redirects=True)
                if resp.status_code == 200:
                    return resp.text, True
                print(f"  HTTP status: {resp.status_code}")
        except Exception as e:
            print(f"  HTTP error: {e}")
        return "", False

    async def fetch_list(self, url: str) -> list[dict]:
        return []
