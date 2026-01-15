from typing import Optional

from models.proxy import Proxy
from playwright.async_api import Browser, BrowserContext, async_playwright

from .base import BaseFetcher


class BrowserFetcher(BaseFetcher):
    def __init__(self, max_concurrency: int = 2, timeout_ms: int = 30000, headless: bool = True):
        self.timeout_ms = timeout_ms
        self.default_headless = headless
        self._pw = None
        self._browsers: dict[bool, Browser] = {}  # headless -> browser
        self._contexts: dict[bool, BrowserContext] = {}  # headless -> context

    async def _get_context(self, headless: bool) -> BrowserContext:
        """获取或创建指定模式的浏览器上下文"""
        if headless in self._contexts:
            return self._contexts[headless]

        if not self._pw:
            self._pw = await async_playwright().start()

        browser = await self._pw.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
        self._browsers[headless] = browser
        self._contexts[headless] = context
        print(f"[Browser] 启动浏览器 (headless={headless})")
        return context

    async def fetch(self, url: str, proxy: Optional[Proxy] = None, headless: Optional[bool] = None) -> tuple[str, bool]:
        """用新标签页抓取"""
        if headless is None:
            headless = self.default_headless

        context = await self._get_context(headless)
        print(f"  [Browser] Opening tab (headless={headless}): {url[:50]}...")
        page = await context.new_page()
        try:
            await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
            await page.goto(url, timeout=self.timeout_ms)

            await page.wait_for_function(
                """() => {
                    const html = document.documentElement.outerHTML;
                    if (html.length < 5000) return false;
                    if (html.toLowerCase().includes('captcha')) return false;
                    if (html.toLowerCase().includes('datadome')) return false;
                    return true;
                }""",
                timeout=120000,
            )

            html = await page.content()
            print(f"  [Browser] Got {len(html)} bytes")
            return html, True
        except Exception as e:
            print(f"  [Browser] Error: {e}")
            await page.close()
            return "", False

    async def fetch_list(self, url: str) -> list[dict]:
        return []

    async def close(self):
        for headless, context in self._contexts.items():
            await context.close()
        for headless, browser in self._browsers.items():
            await browser.close()
        if self._pw:
            await self._pw.stop()
        print("[Browser] 所有浏览器已关闭")
