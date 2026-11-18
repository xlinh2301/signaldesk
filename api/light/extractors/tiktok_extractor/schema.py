from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional, List
import json
import time

SCHEMA_VERSION = "1"


@dataclass
class TikTokMetadata:
    schema_version: str = SCHEMA_VERSION
    url: Optional[str] = None
    id: Optional[str] = None
    caption: Optional[str] = None
    author_username: Optional[str] = None
    author_nickname: Optional[str] = None
    view: Optional[int] = None
    like: Optional[int] = None
    comment: Optional[int] = None
    share: Optional[int] = None
    save: Optional[int] = None
    duration_sec: Optional[float] = None
    create_time: Optional[int] = None
    music: Optional[str] = None
    hashtags: List[str] = field(default_factory=list)
    thumbnail: Optional[str] = None
    video_url: Optional[str] = None
    source_engine: Optional[str] = None
    crawled_at: int = field(default_factory=lambda: int(time.time()))

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=indent)

    def to_dict(self) -> dict:
        return asdict(self)
