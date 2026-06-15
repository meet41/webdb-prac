from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.engine.url import URL
import aiomysql
from app.config import settings


async def create_parent_db_if_not_exists():
    conn = await aiomysql.connect(
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        autocommit=True
    )
    async with conn.cursor() as cursor:
        await cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{settings.MYSQL_MYDB}`")
    conn.close()

# Step 2 — Engine for parent DB

DATABASE_URL = URL.create(
    drivername="mysql+aiomysql",
    username=settings.MYSQL_USER,
    password=settings.MYSQL_PASSWORD,
    host=settings.MYSQL_HOST,
    port=int(settings.MYSQL_PORT),
    database=settings.MYSQL_MYDB
)

engine = create_async_engine(
    DATABASE_URL,
    pool_size=3,
    max_overflow=2,   
    pool_timeout=10,
    pool_pre_ping=False,
    pool_recycle=1800,
    pool_use_lifo=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session