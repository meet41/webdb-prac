from fastapi import HTTPException
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.engine.url import URL
import aiomysql
from app.config import settings
from app.core.db.base import TenantBase
from app.modules.projects.models import Projects, ProjectMembers
from app.modules.sources.models import Source
from app.modules.destinations.models import Destination
from app.modules.connections.models import Connection
from app.modules.issues.models import Issue, IssueTrigger

async def get_provisioning_pool():  # Creating a connection pool
    pool=await aiomysql.create_pool(
        host=settings.MYSQL_HOST,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        port=int(settings.MYSQL_PORT),
        minsize=1,
        maxsize=20,
        autocommit=True
    )
    return pool

async def create_tenant_db(pool,db_name:str): #Create an empty database in mysql 
    async with pool.acquire() as conn:  # take one connection from pool 
        async with conn.cursor() as cursor: #open cursor to execute Sql
            await cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}`")

async def initialize_tenant_tables(db_name:str): # initialize tenant tables # connect with the empty_database 
    tenant_url=URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        database=db_name
    )
    tenant_engine=create_async_engine(tenant_url) #Creates a brand new engine pointing to tenant DB only
    async with tenant_engine.begin() as conn: #Opens a connection to tenant DB
        await conn.run_sync(TenantBase.metadata.create_all) #run_sync wraps it because create_all is not async
    await tenant_engine.dispose()  #Closes tenant engine after tables created


async def provision_child_db(db_name:str):
    pool=await get_provisioning_pool()  #Creates aiomysql connection pool
    try:
        await create_tenant_db(pool,db_name)
        await initialize_tenant_tables(db_name)
    except Exception as e:
        raise HTTPException(status_code=500,detail=f"Tenant DB creation failed:{str(e)}")
    finally:
        pool.close()
        await pool.wait_closed()


async def drop_tenant_db(db_name: str):
    pool = await get_provisioning_pool()
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(f"DROP DATABASE IF EXISTS `{db_name}`")
    finally:
        pool.close()
        await pool.wait_closed()