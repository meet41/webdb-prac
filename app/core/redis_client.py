import redis.asyncio as aioredis
from app.config import settings

_pool:   aioredis.ConnectionPool | None = None
_client: aioredis.Redis          | None = None

def get_async_redis() -> aioredis.Redis:
    global _pool, _client
    if _client is None:
        _pool   = aioredis.ConnectionPool.from_url(
            settings.REDIS_CACHE_URL,
            max_connections=500,
            decode_responses=True,
        )
        _client = aioredis.Redis(connection_pool=_pool)
    return _client