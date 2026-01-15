import asyncio
import fnmatch
import random
import time
from typing import Optional
from urllib.parse import urlparse

import httpx
from models.proxy import Proxy


class ProxyPool:
    def __init__(self, config: dict):
        self.pool_config = config.get("pool", {})
        self.rules = config.get("rules", {})
        self.proxies: list[Proxy] = []
        self.lock = asyncio.Lock()
        self._check_url = "https://httpbin.org/ip"

    async def init(self, config: dict):
        for p in config.get("proxies", []):
            self.proxies.append(
                Proxy(
                    host=p["host"],
                    port=p["port"],
                    protocol=p.get("protocol", "http"),
                    username=p.get("username", ""),
                    password=p.get("password", ""),
                )
            )
        api_config = config.get("api", {})
        if api_config.get("enabled"):
            await self._fetch_from_api(api_config)
        if self.proxies:
            await self.check_all()

    async def _fetch_from_api(self, api_config: dict):
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(api_config["url"])
                if api_config["format"] == "json":
                    for item in resp.json():
                        self.proxies.append(Proxy(**item))
        except Exception:
            pass

    def get_policy(self, url: str) -> str:
        domain = urlparse(url).netloc
        for pattern, policy in self.rules.items():
            if fnmatch.fnmatch(domain, pattern):
                return str(policy).lower()
        return "auto"

    async def get_proxy(self) -> Optional[Proxy]:
        async with self.lock:
            max_fail = self.pool_config.get("max_fail_count", 3)
            available = [p for p in self.proxies if p.fail_count < max_fail]
            if not available:
                return None
            available.sort(key=lambda p: (p.fail_count, p.avg_latency))
            return random.choice(available[: max(1, len(available) // 2)])

    async def mark_success(self, proxy: Proxy, latency: float):
        async with self.lock:
            proxy.fail_count = max(0, proxy.fail_count - 1)
            proxy.avg_latency = (proxy.avg_latency + latency) / 2 if proxy.avg_latency else latency

    async def mark_failed(self, proxy: Proxy):
        async with self.lock:
            proxy.fail_count += 1
            max_fail = self.pool_config.get("max_fail_count", 3)
            if proxy.fail_count >= max_fail and proxy in self.proxies:
                self.proxies.remove(proxy)

    async def check_proxy(self, proxy: Proxy) -> bool:
        try:
            timeout = self.pool_config.get("check_timeout", 10)
            async with httpx.AsyncClient(proxy=proxy.url, timeout=timeout) as client:
                start = time.time()
                resp = await client.get(self._check_url)
                if resp.status_code == 200:
                    await self.mark_success(proxy, time.time() - start)
                    return True
        except Exception:
            pass
        await self.mark_failed(proxy)
        return False

    async def check_all(self):
        tasks = [self.check_proxy(p) for p in self.proxies.copy()]
        await asyncio.gather(*tasks)

    @property
    def available_count(self) -> int:
        max_fail = self.pool_config.get("max_fail_count", 3)
        return len([p for p in self.proxies if p.fail_count < max_fail])
