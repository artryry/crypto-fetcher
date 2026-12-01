from typing import Final

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init

from app.core.config import get_settings
from app.core.enums import Ticker
from app.core.logging import configure_logging


celery_app = Celery(
    "crypto_fetcher",
    broker=str(get_settings().celery_broker_url),
    include=["app.tasks.prices"],
)

celery_app.conf.update(
    worker_redirect_stdouts=False,
    beat_schedule={
        f"fetch-index-price-{ticker.value}": {
            "task": "prices.fetch_index_price",
            "schedule": crontab(),
            "args": [ticker.value],
            "options": {"expires": get_settings().fetch_expires_seconds},
        }
        for ticker in Ticker
    },
)


@worker_process_init.connect
def _configure_worker_logging(**kwargs: object) -> None:
    configure_logging(get_settings().log_level)
