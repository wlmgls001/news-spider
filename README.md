# Spider - 有色金属新闻爬虫

多源新闻抓取工具，支持 RSS、HTTP、Playwright 浏览器三种抓取方式。

## 安装

```bash
# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium
```

## 配置

### 新闻源配置 `config/sources.yaml`

```yaml
sources:
  - name: reuters
    url: https://www.reuters.com/markets/commodities
    fetcher: browser      # 抓取方式: rss / http / browser
    headless: false       # 是否无头模式（反爬强的站点设为 false）
    weight: 0.9
    keywords: [nickel, copper, aluminum]

  - name: antara
    rss_url: https://www.antaranews.com/rss/ekonomi
    fetcher: rss
    weight: 0.8

browser_config:
  max_concurrency: 2
  timeout_ms: 30000
  headless: true          # 全局默认无头模式
```

### 代理配置 `config/proxies.yaml`

```yaml
proxies:
  - host: proxy.example.com
    port: 8080
    username: user
    password: pass

# 域名代理策略: true/false/auto
domain_rules:
  reuters.com: auto
  lme.com: true
```

## 运行

```bash
python main.py
```

## 项目结构

```
spider/
├── config/
│   ├── sources.yaml      # 新闻源配置
│   └── proxies.yaml      # 代理配置
├── core/
│   └── dispatcher.py     # 调度器
├── fetchers/
│   ├── rss_fetcher.py    # RSS 抓取
│   ├── http_fetcher.py   # HTTP 抓取
│   └── browser_fetcher.py # Playwright 浏览器抓取
├── extractors/
│   ├── content_extractor.py  # 正文提取
│   └── list_parser.py    # 列表页解析
├── storage/
│   └── sqlite_store.py   # SQLite 存储 & 去重
├── models/
│   ├── article.py        # 文章模型
│   └── proxy.py          # 代理模型
├── proxy/
│   └── pool.py           # 代理池
├── data/
│   └── articles.db       # SQLite 数据库（自动创建）
└── main.py               # 入口
```

## 抓取流程

1. 获取列表页（RSS / HTML）
2. 解析文章链接
3. 去重检查（SQLite）
4. 下钻抓取正文
5. 提取内容并存储

## 特性

- 三层抓取架构：RSS → HTTP → Browser（自动降级）
- 按源配置 headless 模式（应对不同反爬策略）
- URL 去重，避免重复抓取
- 代理池支持，按域名配置策略
- 自动过滤 PDF 等非 HTML 链接
