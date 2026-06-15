from celery import Celery
from kombu import Queue
from app.config import settings

celery_app = Celery(
    "webhook_platform",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_URL,
    include=[
        "app.tasks.ingest_processor",
        "app.tasks.delivery",
        "app.tasks.send_issue_email", 
        "app.tasks.org_cleanup",
    ],
)

_queues = [Queue(f"ingest_{i}") for i in range(settings.INGEST_QUEUE_SHARDS)]

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Reliability
    task_acks_late=True,
    task_reject_on_worker_lost=True,

    # Queue config - unified ingest queue for both ingestion and delivery
    task_queues=_queues,
    task_default_queue="ingest_0",
    broker_pool_limit=50,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    result_expires=3600,
    timezone="UTC",
    enable_utc=True,
    task_annotations={
        "app.tasks.ingest_processor.process_ingest_event": {
            "max_retries": 5,
            "default_retry_delay": 2,
        },
        "app.tasks.delivery.deliver_webhook": {
            "max_retries": 3,
            "default_retry_delay": 10,
        },
    },
    beat_schedule={
    "purge-expired-orgs-daily": {
        "task": "app.tasks.org_cleanup.purge_expired_organizations",
        # "schedule": 86400.0,  # every 24 hours
        "schedule" : 60, # every 1 minute
    },
    },
)
