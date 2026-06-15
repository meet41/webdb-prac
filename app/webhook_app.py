from contextlib import asynccontextmanager
from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware
from app.modules.webhook_ingestion.routes import router as ingestion_router
from app.config import settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield  

app = FastAPI(title="Webhook Ingestion", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.JWT_SECRET_KEY)
app.include_router(ingestion_router)