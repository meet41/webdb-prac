from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.modules.sources.models import Source
from app.modules.connections.models import Connection
from app.modules.destinations.models import Destination
from app.modules.projects.models import Projects
from app.modules.organizations.models import Organizations


async def get_active_source_by_token(db: AsyncSession,source_token: str):
    result = await db.execute(select(Source).where(Source.source_token == source_token,Source.is_active == True))
    return result.scalar_one_or_none()


async def get_active_connections_with_destinations(db: AsyncSession,source_id: int) -> list[dict]:
    result = await db.execute(select(
            Connection.id.label("connection_id"),
            Connection.connection_name,
            Connection.destination_id,
            Destination.destination_url,
            Destination.auth_type,
            Destination.auth_config,
            Connection.rules.label("rules"),
        )
        .join(
            Destination,
            Connection.destination_id == Destination.id,
        )
        .where(
            Connection.source_id == source_id,
            Connection.is_active == True,
            Destination.is_active == True,
        )
    )
    rows = result.all()
    
    return [
        {
            "connection_id": row.connection_id,
            "connection_name": row.connection_name,
            "destination_id": row.destination_id,
            "destination_url": row.destination_url,
            "auth_type": row.auth_type or "none",
            "auth_config": row.auth_config or {},
            "rules": row.rules or {},
        }
        for row in rows
    ]

async def get_org_by_database_name(db: AsyncSession,database_name: str) -> Organizations | None:
    result = await db.execute(select(Organizations).where(Organizations.database_name == database_name))
    return result.scalar_one_or_none()