from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class NewsArticle:
    title_en: str
    description: str
    source_name: str
    source_type: str
    source_url: str = ""
    source_channel: str = ""
    published_at: datetime | None = None
    topic: str = ""
    topics: list[str] = field(default_factory=list)
    content_hash: str = ""
    image_url: str = ""
    video_url: str = ""
    media_path: str = ""
    media_type: str = ""

    @property
    def source(self) -> str:
        return self.source_channel or self.source_name

    @property
    def raw_text(self) -> str:
        return f"{self.title_en}\n\n{self.description}".strip()

    @property
    def media_url(self) -> str:
        if self.media_type == "video" and self.video_url:
            return self.video_url
        if self.media_type == "photo" and self.image_url:
            return self.image_url
        return self.video_url or self.image_url


@dataclass(slots=True)
class TranslatedNews:
    title: str
    body: str
    summary: str
    market_impact: str = ""
    title_ru: str = ""
    body_ru: str = ""
    summary_ru: str = ""
    market_impact_ru: str = ""
