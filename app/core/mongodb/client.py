from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings

# FastAPI singleton — safe, one loop that never closes
_fastapi_client: AsyncIOMotorClient | None = None

def get_fastapi_mongo_client() -> AsyncIOMotorClient:
    global _fastapi_client
    if _fastapi_client is None:
        _fastapi_client = AsyncIOMotorClient(
            settings.MONGO_URI,
            maxPoolSize=50,
            minPoolSize=5,
            serverSelectionTimeoutMS=5000,
            socketTimeoutMS=5000,
            connect=False,
        )
    return _fastapi_client

# Celery — NO singleton, always fresh inside asyncio.run()
def get_celery_mongo_client() -> AsyncIOMotorClient:
    return AsyncIOMotorClient(
        settings.MONGO_URI,
        maxPoolSize=3,
        minPoolSize=0,
        serverSelectionTimeoutMS=5000,
        socketTimeoutMS=5000,
        connect=False,
    )

def get_org_mongo_db(org_id: int, client: AsyncIOMotorClient = None):
    if client is None:
        client = get_fastapi_mongo_client()
    return client[f"org_{org_id}_db"]


def get_project_collection(org_id: int, project_id: int, collection: str,
                            client: AsyncIOMotorClient = None):
    db = get_org_mongo_db(org_id, client)
    return db[f"proj_{project_id}_{collection}"]


# ── Index management ────────────────────────────────────────────────────────
# webhook_events / delivery_attempts collections are created dynamically per
# org+project, so indexes are ensured lazily (idempotent — create_index is a
# cheap no-op if the index already exists) and cached per-process so we don't
# re-issue the createIndex command on every insert.
_indexed_collections: set[str] = set()


async def ensure_event_indexes(org_id: int, project_id: int, client: AsyncIOMotorClient = None) -> None:
    """Create indexes on webhook_events + delivery_attempts for fast analytics queries.

    Indexes:
      - webhook_events: status, source_token, received_at (desc), event_id (unique),
        compound (status, received_at) for status+date aggregations.
      - delivery_attempts: event_id, connection_id, attempted_at (desc).
    """
    key = f"{org_id}:{project_id}"
    if key in _indexed_collections:
        return

    events = get_project_collection(org_id, project_id, "webhook_events", client)
    attempts = get_project_collection(org_id, project_id, "delivery_attempts", client)

    try:
        await events.create_index("status")
        await events.create_index("source_token")
        await events.create_index([("received_at", -1)])
        await events.create_index([("status", 1), ("received_at", -1)])
        await events.create_index("event_id", unique=True)

        await attempts.create_index("event_id")
        await attempts.create_index("connection_id")
        await attempts.create_index([("attempted_at", -1)])

        _indexed_collections.add(key)
    except Exception:
        # Index creation failures shouldn't block ingestion/analytics —
        # queries still work without indexes, just slower.
        pass