import time

from extractors import extract_content, needs_browser
from fetchers import BrowserFetcher, HttpFetcher, RSSFetcher
from models import Article
from proxy import ProxyPool


class Dispatcher:
    def __init__(self, browser_config: dict, proxy_pool: ProxyPool):
        self.rss = RSSFetcher()
        self.http = HttpFetcher()
        self.browser = BrowserFetcher(
            max_concurrency=browser_config.get("max_concurrency", 2),
            timeout_ms=browser_config.get("timeout_ms", 30000),
            headless=browser_config.get("headless", True),
        )
        self.proxy_pool = proxy_pool

    async def _browser_fetch(self, url: str, use_proxy: bool, headless: bool) -> tuple[str, bool]:
        proxy = await self.proxy_pool.get_proxy() if use_proxy else None
        start = time.time()
        html, ok = await self.browser.fetch(url, proxy, headless=headless)
        if proxy:
            if ok:
                await self.proxy_pool.mark_success(proxy, time.time() - start)
            else:
                await self.proxy_pool.mark_failed(proxy)
        return html, ok

    async def fetch_list_page(self, source_config: dict) -> tuple[str, bool]:
        """抓取列表页，只返回HTML不做内容提取"""
        fetcher_type = source_config.get("fetcher", "http")
        policy = self.proxy_pool.get_policy(source_config["url"])
        use_proxy = policy == "true"
        headless = source_config.get("headless", True)

        if fetcher_type == "browser":
            return await self._browser_fetch(source_config["url"], use_proxy, headless)
        else:
            html, ok = await self.http.fetch(source_config["url"], None)
            if not ok and policy == "auto":
                proxy = await self.proxy_pool.get_proxy()
                html, ok = await self.http.fetch(source_config["url"], proxy)
            if not ok:
                html, ok = await self._browser_fetch(source_config["url"], use_proxy, headless)
            return html, ok

    async def fetch_article(self, source_config: dict, url: str) -> Article | None:
        fetcher_type = source_config.get("fetcher", "http")
        policy = self.proxy_pool.get_policy(url)
        headless = source_config.get("headless", True)

        if fetcher_type == "browser":
            use_proxy = policy == "true"
            html, ok = await self._browser_fetch(url, use_proxy, headless)
            if not ok:
                print("  Browser fetch failed")
                return None
            used_fetcher = "browser"
        else:
            html, ok = await self.http.fetch(url, None)
            used_fetcher = "http"

            if not ok and policy == "auto":
                proxy = await self.proxy_pool.get_proxy()
                html, ok = await self.http.fetch(url, proxy)

            if not ok or needs_browser(html):
                use_proxy = policy in ("true", "auto")
                html, ok = await self._browser_fetch(url, use_proxy, headless)
                used_fetcher = "browser"
                if not ok:
                    return None

        content, valid = extract_content(html)
        if not valid:
            return None

        return Article(
            source=source_config["name"],
            url=url,
            title="",
            content=content,
            fetcher_used=used_fetcher,
            weight=source_config.get("weight", 0.5),
        )

    async def close(self):
        await self.browser.close()
