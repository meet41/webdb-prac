import asyncio
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, delete, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.engine.url import URL

from app.celery_app import celery_app
from app.config import settings
from app.modules.organizations.models import Organizations, OrganizationMembers, OrganizationJoinRequests


def _make_parent_engine():
    url = URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        database=settings.MYSQL_MYDB,
    )
    return create_async_engine(
        url,
        pool_size=3,
        max_overflow=2,
        pool_timeout=10,
        pool_pre_ping=True,   # verify connections are alive before use
        pool_recycle=1800,
        pool_use_lifo=True,
        echo=False,
    )


def _make_tenant_engine(database_name: str):
    """Fresh engine for a tenant DB — same reasoning as above."""
    url = URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        database=database_name,
    )
    return create_async_engine(
        url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=10,
        pool_pre_ping=True,
        echo=False,
    )


@celery_app.task(name="app.tasks.org_cleanup.purge_expired_organizations")
def purge_expired_organizations():
    asyncio.run(_purge())


async def _purge():
    # cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)  # every 5 minutes

    # Build a fresh engine + sessionmaker bound to THIS event loop.
    engine = _make_parent_engine()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with session_factory() as db:
            result = await db.execute(
                select(Organizations).where(
                    Organizations.is_active == False,
                    Organizations.deactivated_at != None,
                    Organizations.deactivated_at <= cutoff,
                )
            )
            orgs = result.scalars().all()

            for org in orgs:
                # Drop the tenant database using its own fresh engine.
                tenant_engine = _make_tenant_engine(org.database_name)
                try:
                    async with tenant_engine.begin() as conn:
                        await conn.execute(
                            text(f"DROP DATABASE IF EXISTS `{org.database_name}`")
                        )
                except Exception as exc:
                    # Log and continue — don't let one failure block other orgs.
                    print(
                        f"[org_cleanup] Failed to drop DB '{org.database_name}': {exc}"
                    )
                finally:
                    await tenant_engine.dispose()

                # Hard-delete org rows from the parent DB.
                await db.execute(
                    delete(OrganizationMembers).where(
                        OrganizationMembers.organization_id == org.id
                    )
                )
                await db.execute(
                    delete(OrganizationJoinRequests).where(
                        OrganizationJoinRequests.organization_id == org.id
                    )
                )
                await db.execute(
                    delete(Organizations).where(Organizations.id == org.id)
                )

            await db.commit()
    finally:
        # Always release pool connections back to the OS before the loop closes.
        await engine.dispose()