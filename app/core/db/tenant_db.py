from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.engine.url import URL
from app.config import settings

tenant_engines = {}
tenant_sessionmakers = {}          # ADDED from tenent_db.py


def get_tenant_sessionmaker(db_name: str):
    """Reuse existing sessionmaker — only ONE engine per tenant ever created."""
    if db_name in tenant_sessionmakers:
        return tenant_sessionmakers[db_name]

    tenant_url = URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        database=db_name
    )

    engine = create_async_engine(
        tenant_url,
        pool_size=3,            # reduced — prevents Too many connections
        max_overflow=2,
        pool_timeout=5,
        pool_pre_ping=False,
        pool_recycle=1800,
        pool_use_lifo=True,
        echo=False,
    )

    tenant_engines[db_name] = engine
    tenant_sessionmakers[db_name] = async_sessionmaker(
        engine,
        expire_on_commit=False
    )
    return tenant_sessionmakers[db_name]


def get_tenant_engine(db_name: str):
    """Used by organization provisioning."""
    get_tenant_sessionmaker(db_name)   # ensures engine is created
    return tenant_engines[db_name]


async def get_tenant_db_session(db_name: str):
    """Async generator — use with FastAPI Depends."""
    sessionmaker = get_tenant_sessionmaker(db_name)
    async with sessionmaker() as session:
        yield session


def get_tenant_async_session(db_name: str):
    """Returns session directly — use with async with in service layer."""
    return get_tenant_sessionmaker(db_name)()


async def close_all_tenant_engines():
    """Called on app shutdown in main.py lifespan."""
    for engine in tenant_engines.values():
        await engine.dispose()
    tenant_engines.clear()
    tenant_sessionmakers.clear()