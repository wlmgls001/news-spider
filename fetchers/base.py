from abc import ABC, abstractmethod
from typing import Optional

from models.proxy import Proxy


class BaseFetcher(ABC):
    @abstractmethod
    async def fetch(self, url: str, proxy: Optional[Proxy] = None) -> tuple[str, bool]:
        """返回 (html, success)"""
        pass

    @abstractmethod
    async def fetch_list(self, url: str) -> list[dict]:
        """返回文章列表 [{url, title, published_at}]"""
        pass
