# 有色金属新闻爬虫开发方案（Python）

## 1. 架构概览

```
spider/
├── config/
│   ├── sources.yaml          # 新闻源配置
│   └── proxies.yaml          # 代理池配置
├── fetchers/
│   ├── __init__.py
│   ├── base.py               # 基类
│   ├── rss_fetcher.py        # RSS抓取
│   ├── http_fetcher.py       # HTTP抓取
│   └── browser_fetcher.py    # Playwright抓取
├── proxy/
│   ├── __init__.py
│   ├── pool.py               # 代理池管理
│   └── checker.py            # 代理可用性检测
├── extractors/
│   ├── __init__.py
│   └── content_extractor.py  # 正文抽取
├── models/
│   ├── article.py            # 数据模型
│   └── proxy.py              # 代理模型
├── core/
│   ├── dispatcher.py         # 抓取调度/升级决策
│   └── pipeline.py           # 处理管道
└── main.py
```

## 2. 依赖

```txt
httpx>=0.27.0
feedparser>=6.0.0
trafilatura>=1.6.0
playwright>=1.40.0
pyyaml>=6.0
pydantic>=2.0
```

## 3. 新闻源配置 (sources.yaml)

```yaml
sources:
  # 第一梯队 - 核心源
  - name: reuters
    url: https://www.reuters.com/markets/commodities/metals
    fetcher: http          # 默认HTTP
    weight: 0.9
    keywords: [nickel, copper, aluminum, zinc, lead, tin]

  - name: lme
    url: https://www.lme.com
    fetcher: http
    weight: 0.9
    type: data             # 数据类，非新闻

  - name: antara
    url: https://www.antaranews.com
    rss_url: https://www.antaranews.com/rss/ekonomi
    fetcher: rss           # 优先RSS
    weight: 0.8
    keywords: [nikel, ESDM, RKAB]

  # 第二梯队 - 行业源
  - name: fastmarkets
    url: https://www.fastmarkets.com/insights
    fetcher: browser       # 已知需要浏览器
    weight: 0.6


# Playwright约束
browser_config:
  max_concurrency: 2
  timeout_ms: 30000
  headless: true
```

### 3.1 代理配置 (proxies.yaml) - 统一管理

```yaml
# ========== 代理池行为配置 ==========
pool:
  enabled: true
  check_interval: 300        # 代理检测间隔(秒)
  min_pool_size: 5           # 最小可用代理数
  max_fail_count: 3          # 最大失败次数后移除
  check_timeout: 10          # 代理检测超时

# ========== 代理来源 ==========
# 方式1: 静态代理列表
proxies:
  - host: 127.0.0.1
    port: 7890
    protocol: http           # http / https / socks5
    # username: ""           # 可选
    # password: ""           # 可选

  - host: proxy.example.com
    port: 8080
    protocol: socks5
    username: user
    password: pass

# 方式2: 代理API（动态获取）
api:
  enabled: false
  url: "http://your-proxy-api.com/get"
  format: json               # json / text
  count_per_request: 10

# ========== 域名代理策略 ==========
# true: 强制使用代理
# false: 禁止使用代理
# auto: 直连失败后自动切换代理（默认）
rules:
  "*.fastmarkets.com": true  # 行业站，强制代理
  "*.reuters.com": false     # Reuters直连即可
  "*.antaranews.com": false  # ANTARA直连即可
  "*": auto                  # 其他域名：失败后自动切换
```

## 4. 核心代码

### 4.1 数据模型 (models/article.py)

```python
from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class Article(BaseModel):
    source: str
    url: str
    title: str
    content: str
    published_at: Optional[datetime] = None
    fetcher_used: str  # rss/http/browser
    weight: float = 0.5
```

### 4.2 代理模型 (models/proxy.py)

```python
from pydantic import BaseModel
from enum import Enum

class ProxyProtocol(str, Enum):
    HTTP = "http"
    HTTPS = "https"
    SOCKS5 = "socks5"

class Proxy(BaseModel):
    host: str
    port: int
    protocol: ProxyProtocol = ProxyProtocol.HTTP
    username: str = ""
    password: str = ""
    fail_count: int = 0
    last_used: float = 0
    avg_latency: float = 0

    @property
    def url(self) -> str:
        auth = f"{self.username}:{self.password}@" if self.username else ""
        return f"{self.protocol}://{auth}{self.host}:{self.port}"
```

### 4.3 代理池管理 (proxy/pool.py)

```python
import asyncio
import random
import time
import fnmatch
import httpx
from typing import Optional
from urllib.parse import urlparse
from models.proxy import Proxy

class ProxyPool:
    def __init__(self, config: dict):
        """
        config 来自 proxies.yaml，结构：
        {
            "pool": {...},
            "proxies": [...],
            "api": {...},
            "rules": {...}
        }
        """
        self.pool_config = config.get("pool", {})
        self.rules = config.get("rules", {})
        self.proxies: list[Proxy] = []
        self.lock = asyncio.Lock()
        self._check_url = "https://httpbin.org/ip"

    async def init(self, config: dict):
        """初始化：加载代理并检测"""
        # 加载静态代理
        for p in config.get("proxies", []):
            self.proxies.append(Proxy(
                host=p["host"],
                port=p["port"],
                protocol=p.get("protocol", "http"),
                username=p.get("username", ""),
                password=p.get("password", "")
            ))
        # 从API获取
        api_config = config.get("api", {})
        if api_config.get("enabled"):
            await self._fetch_from_api(api_config)
        # 检测所有代理
        await self.check_all()

    async def _fetch_from_api(self, api_config: dict):
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(api_config["url"])
            if api_config["format"] == "json":
                for item in resp.json():
                    self.proxies.append(Proxy(**item))

    def get_policy(self, url: str) -> str:
        """根据URL获取代理策略"""
        domain = urlparse(url).netloc
        for pattern, policy in self.rules.items():
            if fnmatch.fnmatch(domain, pattern):
                return str(policy)  # "true" / "false" / "auto"
        return "auto"

    async def get_proxy(self) -> Optional[Proxy]:
        """获取一个可用代理"""
        async with self.lock:
            max_fail = self.pool_config.get("max_fail_count", 3)
            available = [p for p in self.proxies if p.fail_count < max_fail]
            if not available:
                return None
            available.sort(key=lambda p: (p.fail_count, p.avg_latency))
            return random.choice(available[:max(1, len(available) // 2)])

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
```

### 4.4 Fetcher基类 (fetchers/base.py)

```python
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
```

### 4.5 RSS Fetcher (fetchers/rss_fetcher.py)

```python
import feedparser
import httpx
from typing import Optional
from .base import BaseFetcher
from models.proxy import Proxy

class RSSFetcher(BaseFetcher):
    async def fetch_list(self, rss_url: str, proxy: Optional[Proxy] = None) -> list[dict]:
        proxy_url = proxy.url if proxy else None
        async with httpx.AsyncClient(timeout=10, proxy=proxy_url) as client:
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

    async def fetch(self, url: str, proxy: Optional[Proxy] = None) -> tuple[str, bool]:
        return "", False
```

### 4.6 HTTP Fetcher (fetchers/http_fetcher.py)

```python
import httpx
from typing import Optional
from .base import BaseFetcher
from models.proxy import Proxy

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

class HttpFetcher(BaseFetcher):
    async def fetch(self, url: str, proxy: Optional[Proxy] = None) -> tuple[str, bool]:
        proxy_url = proxy.url if proxy else None
        try:
            async with httpx.AsyncClient(timeout=15, headers=HEADERS, proxy=proxy_url) as client:
                resp = await client.get(url, follow_redirects=True)
                if resp.status_code == 200:
                    return resp.text, True
        except Exception:
            pass
        return "", False

    async def fetch_list(self, url: str) -> list[dict]:
        return []
```

### 4.7 Browser Fetcher (fetchers/browser_fetcher.py)

```python
import asyncio
from typing import Optional
from playwright.async_api import async_playwright
from .base import BaseFetcher
from models.proxy import Proxy

class BrowserFetcher(BaseFetcher):
    def __init__(self, max_concurrency: int = 2, timeout_ms: int = 30000):
        self.max_concurrency = max_concurrency
        self.timeout_ms = timeout_ms
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self._pw = None
        self._browser = None

    async def _get_browser(self, proxy: Optional[Proxy] = None):
        """获取浏览器实例，支持代理"""
        if not self._pw:
            self._pw = await async_playwright().start()

        launch_options = {"headless": True}
        if proxy:
            launch_options["proxy"] = {
                "server": f"{proxy.protocol}://{proxy.host}:{proxy.port}",
            }
            if proxy.username:
                launch_options["proxy"]["username"] = proxy.username
                launch_options["proxy"]["password"] = proxy.password

        return await self._pw.chromium.launch(**launch_options)

    async def fetch(self, url: str, proxy: Optional[Proxy] = None) -> tuple[str, bool]:
        async with self.semaphore:
            browser = None
            try:
                browser = await self._get_browser(proxy)
                context = await browser.new_context()
                page = await context.new_page()
                await page.goto(url, timeout=self.timeout_ms)
                await page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
                html = await page.content()
                await context.close()
                await browser.close()
                return html, True
            except Exception:
                if browser:
                    await browser.close()
                return "", False

    async def fetch_list(self, url: str) -> list[dict]:
        return []

    async def close(self):
        if self._pw:
            await self._pw.stop()
```

### 4.8 正文抽取 (extractors/content_extractor.py)

```python
import trafilatura

MIN_CONTENT_LENGTH = 100

def extract_content(html: str) -> tuple[str, bool]:
    content = trafilatura.extract(html) or ""
    is_valid = len(content) >= MIN_CONTENT_LENGTH
    return content, is_valid

def needs_browser(html: str) -> bool:
    content, is_valid = extract_content(html)
    if not is_valid:
        return True
    skeleton_markers = ["loading", "skeleton", "__NEXT_DATA__"]
    return any(m in html.lower() for m in skeleton_markers) and not is_valid
```

### 4.9 调度器 (core/dispatcher.py)

```python
import time
from fetchers.rss_fetcher import RSSFetcher
from fetchers.http_fetcher import HttpFetcher
from fetchers.browser_fetcher import BrowserFetcher
from extractors.content_extractor import extract_content, needs_browser
from proxy.pool import ProxyPool
from models.article import Article

class Dispatcher:
    def __init__(self, browser_config: dict, proxy_pool: ProxyPool):
        self.rss = RSSFetcher()
        self.http = HttpFetcher()
        self.browser = BrowserFetcher(
            max_concurrency=browser_config.get("max_concurrency", 2),
            timeout_ms=browser_config.get("timeout_ms", 30000)
        )
        self.proxy_pool = proxy_pool

    async def _fetch_with_proxy(self, fetcher, url: str, use_proxy: bool) -> tuple[str, bool]:
        proxy = await self.proxy_pool.get_proxy() if use_proxy else None
        start = time.time()
        html, ok = await fetcher.fetch(url, proxy)
        if proxy:
            if ok:
                await self.proxy_pool.mark_success(proxy, time.time() - start)
            else:
                await self.proxy_pool.mark_failed(proxy)
        return html, ok

    async def fetch_article(self, source_config: dict, url: str) -> Article | None:
        fetcher_type = source_config.get("fetcher", "http")
        policy = self.proxy_pool.get_policy(url)  # true/false/auto

        if fetcher_type == "browser":
            use_proxy = policy in ("true", "True", True)
            html, ok = await self._fetch_with_proxy(self.browser, url, use_proxy)
            if not ok:
                return None
        else:
            # 1. 先直连
            html, ok = await self.http.fetch(url, None)

            # 2. 失败且policy=auto -> 用代理重试
            if not ok and policy in ("auto", "Auto"):
                html, ok = await self._fetch_with_proxy(self.http, url, True)

            # 3. 仍失败或需要浏览器 -> 升级
            if not ok or needs_browser(html):
                use_proxy = policy in ("true", "True", True, "auto", "Auto")
                html, ok = await self._fetch_with_proxy(self.browser, url, use_proxy)
                if not ok:
                    return None

        content, valid = extract_content(html)
        return Article(
            source=source_config["name"],
            url=url,
            title="",
            content=content,
            fetcher_used=fetcher_type,
            weight=source_config.get("weight", 0.5)
        ) if valid else None

    async def close(self):
        await self.browser.close()
```

### 4.10 主入口 (main.py)

```python
import asyncio
import yaml
from core.dispatcher import Dispatcher
from proxy.pool import ProxyPool
from fetchers.rss_fetcher import RSSFetcher

async def main():
    # 加载配置
    with open("config/sources.yaml") as f:
        sources_config = yaml.safe_load(f)
    with open("config/proxies.yaml") as f:
        proxy_config = yaml.safe_load(f)

    # 初始化代理池（传入整个 proxies.yaml 内容）
    proxy_pool = ProxyPool(proxy_config)
    await proxy_pool.init(proxy_config)
    print(f"可用代理: {proxy_pool.available_count}")

    # 初始化调度器
    dispatcher = Dispatcher(
        browser_config=sources_config.get("browser_config", {}),
        proxy_pool=proxy_pool
    )
    rss = RSSFetcher()

    for source in sources_config["sources"]:
        print(f"Processing: {source['name']}")

        if source.get("rss_url"):
            articles = await rss.fetch_list(source["rss_url"])
            for item in articles[:10]:
                article = await dispatcher.fetch_article(source, item["url"])
                if article:
                    article.title = item["title"]
                    print(f"  ✓ {article.title[:50]}")

    await dispatcher.close()

if __name__ == "__main__":
    asyncio.run(main())
```

## 5. 抓取决策流程图（含代理）

```
┌─────────────┐
│  新闻URL    │
└──────┬──────┘
       ▼
┌─────────────────────┐
│ 查询域名代理策略     │
│ (true/false/auto)   │
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ 配置fetcher=browser?│
└──────┬──────────────┘
       │ No
       ▼
┌─────────────────────┐
│ HTTP Fetch (无代理) │
└──────┬──────────────┘
       │ 失败
       ▼
┌─────────────────────┐
│ policy=auto?        │──Yes──▶ HTTP + 代理重试
└──────┬──────────────┘
       │ 仍失败
       ▼
┌─────────────────────┐
│ Playwright + 代理   │
│ (并发≤2, 超时30s)   │
└──────┬──────────────┘
       ▼
┌─────────────────────┐
│ 更新代理状态        │
│ (成功/失败计数)     │
└──────┬──────────────┘
       ▼
┌─────────────┐
│ 返回Article │
└─────────────┘
```

## 6. 关键约束

| 约束项 | 值 |
|--------|-----|
| Playwright并发 | ≤ 2 |
| Playwright超时 | 30s |
| 正文最小长度 | 100字符 |
| HTTP超时 | 15s |
| RSS超时 | 10s |
| 代理检测间隔 | 300s |
| 代理最大失败次数 | 3次后移除 |
| 代理检测超时 | 10s |

## 7. 代理池特性

| 特性 | 说明 |
|------|------|
| 静态代理 | 配置文件预设代理列表 |
| 动态API | 支持从代理API动态获取 |
| 域名规则 | 按域名配置是否强制/禁用代理 |
| 健康检测 | 定期检测代理可用性 |
| 智能选择 | 优先选择延迟低、失败少的代理 |
| 自动淘汰 | 失败超过阈值自动移除 |
| HTTP/SOCKS5 | 支持多种代理协议 |

## 8. 扩展点

1. **去重**: 接入Redis/数据库做URL去重
2. **监控**: 添加抓取成功率、代理可用率指标
3. **输出**: 对接NATS/Kafka消息队列
4. **代理补充**: 代理池低于阈值时自动从API补充
