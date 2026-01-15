from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_validator


class Article(BaseModel):
    source: str
    url: str
    title: str
    content: str
    published_at: Optional[datetime] = None
    fetcher_used: str
    weight: float = 0.5

    @field_validator("published_at", mode="before")
    @classmethod
    def set_published_at(cls, v):
        return v or datetime.now()
