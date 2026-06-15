from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    # --- MySQL Configuration ---
    MYSQL_HOST: str
    MYSQL_PORT: int
    MYSQL_USER: str
    MYSQL_PASSWORD: str
    MYSQL_MYDB: str

    # --- MongoDB & Auth Configuration ---
    MONGO_URI: str
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str
    ACCESS_TOKEN_MINUTES: int
    REFRESH_TOKEN_DAYS: int

    # --- Google OAuth Configuration ---
    GOOGLE_CLIENT_ID: str
    GOOGLE_CLIENT_SECRET: str
    GOOGLE_REDIRECT_URI: str

    # --- Redis Configuration ---
    REDIS_HOST: str
    REDIS_PORT: int

    # --- Celery & Caching Configuration ---
    CELERY_BROKER_URL: str
    CELERY_RESULT_URL: str
    REDIS_CACHE_URL: str
    SOURCE_CACHE_TTL: int
    CONNECTION_CACHE_TTL: int
    INGEST_QUEUE_SHARDS: int

    # --- SMTP / Email Configuration (With Defaults) ---
    SMTP_HOST: str 
    SMTP_PORT: int 
    SMTP_USER: str 
    SMTP_PASSWORD: str
    FROM_EMAIL: str 
    APP_BASE_URL: str = "http://localhost:8000"

    # --- Pydantic Configuration Settings ---
    model_config = SettingsConfigDict(
        env_file=".env",           # Tell Pydantic to read from your .env file
        env_file_encoding="utf-8", 
        extra="ignore"             # Ignore extra variables in .env that aren't defined here
    )

# Instantiate the settings object to be imported elsewhere
settings = Settings()
