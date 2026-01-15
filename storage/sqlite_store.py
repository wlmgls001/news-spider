import sqlite3
from typing import Optional

from models import Article


class SQLiteStore:
    def __init__(self, db_path: str = "data/articles.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        import os

        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                source TEXT NOT NULL,
                title TEXT,
                content TEXT,
                published_at TEXT,
                fetcher_used TEXT,
                weight REAL DEFAULT 0.5,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_url ON articles(url)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_source ON articles(source)")
        conn.commit()
        conn.close()

    def exists(self, url: str) -> bool:
        """检查URL是否已抓取"""
        conn = sqlite3.connect(self.db_path)
        cur = conn.execute("SELECT 1 FROM articles WHERE url = ?", (url,))
        result = cur.fetchone() is not None
        conn.close()
        return result

    def filter_new(self, urls: list[str]) -> list[str]:
        """过滤出未抓取的URL"""
        if not urls:
            return []
        conn = sqlite3.connect(self.db_path)
        placeholders = ",".join("?" * len(urls))
        cur = conn.execute(f"SELECT url FROM articles WHERE url IN ({placeholders})", urls)
        existing = {row[0] for row in cur.fetchall()}
        conn.close()
        return [u for u in urls if u not in existing]

    def save(self, article: Article) -> bool:
        """保存文章，返回是否成功"""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO articles (url, source, title, content, published_at, fetcher_used, weight)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    article.url,
                    article.source,
                    article.title,
                    article.content,
                    article.published_at.isoformat() if article.published_at else None,
                    article.fetcher_used,
                    article.weight,
                ),
            )
            conn.commit()
            return conn.total_changes > 0
        finally:
            conn.close()

    def count(self, source: Optional[str] = None) -> int:
        """统计文章数量"""
        conn = sqlite3.connect(self.db_path)
        if source:
            cur = conn.execute("SELECT COUNT(*) FROM articles WHERE source = ?", (source,))
        else:
            cur = conn.execute("SELECT COUNT(*) FROM articles")
        result = cur.fetchone()[0]
        conn.close()
        return result
