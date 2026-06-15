import json
from dataclasses import dataclass
from typing import Optional
from app.core.redis_client import get_async_redis
from app.config import settings

SOURCE_CACHE_PREFIX = "source_cache:"


@dataclass
class CachedSource:
    """Lightweight representation of a Source row stored in Redis."""
    source_id:     int
    project_id:    int
    org_id:        int
    database_name: str
    auth_type:     str
    auth_config:   Optional[dict]
    is_active:     bool
    event_id_path: Optional[str]

    @property
    def id(self) -> int:          
        return self.source_id


def source_key(source_token: str) -> str:
    return f"{SOURCE_CACHE_PREFIX}{source_token}"


async def get_cached_source(source_token: str) -> Optional[CachedSource]:
    redis = get_async_redis()
    raw   = await redis.get(source_key(source_token))
    if not raw:
        return None
    return CachedSource(**json.loads(raw))


async def set_cached_source(source_token: str, source: CachedSource) -> None:
    redis   = get_async_redis()
    payload = json.dumps({
        "source_id":     source.source_id,
        "project_id":    source.project_id,
        "org_id":        source.org_id,
        "database_name": source.database_name,
        "auth_type":     source.auth_type,
        "auth_config":   source.auth_config,
        "is_active":     source.is_active,
        "event_id_path": source.event_id_path,
    })
    await redis.set(source_key(source_token), payload, ex=settings.SOURCE_CACHE_TTL)


async def invalidate_source_cache(source_token: str):
    redis = get_async_redis()
    await redis.delete(source_key(source_token))


CONN_CACHE_PREFIX = "conn_cache:"


async def invalidate_connections_cache(source_id: int):
    redis = get_async_redis()
    await redis.delete(f"{CONN_CACHE_PREFIX}{source_id}")