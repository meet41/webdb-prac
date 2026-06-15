from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.db.parent_db import get_db
from app.modules.webhook_ingestion.service import ingest_webhook

router = APIRouter(prefix="/ingest", tags=["Webhook Ingestion"])


@router.post("/{source_token}")
async def ingest_webhook_route(source_token: str,request: Request,db: AsyncSession = Depends(get_db)):
    return await ingest_webhook(request=request, source_token=source_token, db=db)
