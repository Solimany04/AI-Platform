# Load the Celery app whenever Django starts, so @shared_task functions
# attach to it (config/celery.py).
from .celery import app as celery_app

__all__ = ("celery_app",)
