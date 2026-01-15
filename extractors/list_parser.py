import json
from urllib.parse import urljoin

from bs4 import BeautifulSoup


def parse_reuters_list(html: str, base_url: str) -> list[dict]:
    """解析 Reuters 列表页，从 JSON-LD 结构化数据中提取"""
    soup = BeautifulSoup(html, "html.parser")
    articles = []

    # 方法1: 从 JSON-LD 结构化数据提取（最可靠）
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string)  # pyright: ignore[reportArgumentType]
            if "mainEntity" in data and "itemListElement" in data["mainEntity"]:
                for item in data["mainEntity"]["itemListElement"]:
                    url = item.get("url", "")
                    if url:
                        # 从URL提取标题（最后一段路径）
                        title = url.rstrip("/").split("/")[-1].replace("-", " ").title()
                        articles.append({"url": url, "title": title})
        except (json.JSONDecodeError, KeyError):
            continue

    if articles:
        return articles[:15]

    # 方法2: 通过 data-testid="Heading" 的链接
    seen_urls = set()
    for link in soup.select('a[data-testid="Heading"]'):
        href = link.get("href", "")
        title = link.get_text(strip=True)
        if not href or not title:
            continue
        if href.endswith("/commodities/") or href.endswith("/metals/"):  # pyright: ignore[reportAttributeAccessIssue]
            continue
        full_url = urljoin(base_url, href)  # pyright: ignore[reportArgumentType]
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)
        articles.append({"url": full_url, "title": title})

    return articles[:15]


def parse_lme_list(html: str, base_url: str) -> list[dict]:
    """解析 LME 列表页"""
    soup = BeautifulSoup(html, "html.parser")
    articles = []
    seen_urls = set()

    for link in soup.select("a[href*='/news/'], a[href*='/en/about/']"):
        href = link.get("href", "")
        title = link.get_text(strip=True)
        if href and title and len(title) > 15:
            full_url = urljoin(base_url, href)  # pyright: ignore[reportArgumentType]
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                articles.append({"url": full_url, "title": title})

    return articles[:10]


def parse_fastmarkets_list(html: str, base_url: str) -> list[dict]:
    """解析 Fastmarkets 列表页"""
    soup = BeautifulSoup(html, "html.parser")
    articles = []
    seen_urls = set()

    for link in soup.select("a[href*='/insights/'], a[href*='/news/']"):
        href = link.get("href", "")
        title = link.get_text(strip=True)
        if href and title and len(title) > 15:
            full_url = urljoin(base_url, href)  # pyright: ignore[reportArgumentType]
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                articles.append({"url": full_url, "title": title})

    return articles[:10]


LIST_PARSERS = {
    "reuters": parse_reuters_list,
    "lme": parse_lme_list,
    "fastmarkets": parse_fastmarkets_list,
}


def parse_list_page(source_name: str, html: str, base_url: str) -> list[dict]:
    parser = LIST_PARSERS.get(source_name)
    if parser:
        return parser(html, base_url)
    return []
