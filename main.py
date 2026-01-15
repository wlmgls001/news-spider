import asyncio

import yaml
from core import Dispatcher
from extractors import parse_list_page
from fetchers import RSSFetcher
from proxy import ProxyPool
from storage import SQLiteStore


async def main():
    with open("config/sources.yaml") as f:
        sources_config = yaml.safe_load(f)
    with open("config/proxies.yaml") as f:
        proxy_config = yaml.safe_load(f)

    proxy_pool = ProxyPool(proxy_config)
    await proxy_pool.init(proxy_config)
    print(f"可用代理: {proxy_pool.available_count}")

    store = SQLiteStore()
    print(f"已存储文章: {store.count()}")

    dispatcher = Dispatcher(browser_config=sources_config.get("browser_config", {}), proxy_pool=proxy_pool)
    rss = RSSFetcher()

    # 处理所有源
    for source in sources_config["sources"]:
        print(f"\n{'='*50}")
        print(f"Processing: {source['name']}")
        print(f"{'='*50}")

        if source.get("rss_url"):
            articles = await rss.fetch_list(source["rss_url"])
            print(f"  Found {len(articles)} articles from RSS")

            # 去重
            urls = [item["url"] for item in articles]
            new_urls = set(store.filter_new(urls))
            articles = [item for item in articles if item["url"] in new_urls]
            # 过滤掉PDF等非HTML链接
            articles = [item for item in articles if not item["url"].lower().endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx"))]
            print(f"  New articles: {len(articles)}")

            for item in articles[:5]:
                article = await dispatcher.fetch_article(source, item["url"])
                if article:
                    article.title = item["title"]
                    if store.save(article):
                        print(f"  ✓ [{article.fetcher_used}] {article.title[:60]}")
                else:
                    print(f"  ✗ {item['title'][:60]}")
        else:
            print(f"  Fetching list page: {source['url']}")
            html, ok = await dispatcher.fetch_list_page(source)
            if not ok:
                print(f"  ✗ Failed to fetch list page")
                continue

            print(f"  [DEBUG] HTML length: {len(html)} bytes")

            # 解析列表页获取文章链接
            articles = parse_list_page(source["name"], html, source["url"])
            print(f"  Found {len(articles)} articles from list page")

            # 去重
            urls = [item["url"] for item in articles]
            new_urls = set(store.filter_new(urls))
            articles = [item for item in articles if item["url"] in new_urls]
            # 过滤掉PDF等非HTML链接
            articles = [item for item in articles if not item["url"].lower().endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx"))]
            print(f"  New articles: {len(articles)}")

            if articles:
                for i, item in enumerate(articles[:5]):
                    print(f"\n  [{i+1}] Drilling: {item['title'][:50]}...")
                    print(f"      URL: {item['url']}")
                    article = await dispatcher.fetch_article(source, item["url"])
                    if article:
                        article.title = item["title"]
                        if store.save(article):
                            print(f"      ✓ [{article.fetcher_used}] Content: {len(article.content)} chars")
                    else:
                        print(f"      ✗ Failed")

    print("\n" + "="*50)
    print(f"抓取完成！总存储: {store.count()} 篇")
    print("浏览器将在5秒后关闭...")
    print("="*50)
    await asyncio.sleep(5)
    await dispatcher.close()


if __name__ == "__main__":
    asyncio.run(main())
