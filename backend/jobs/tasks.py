"""Celery beat tasks for jobs (D-32). The logic is in maintenance.py."""

import logging

from celery import shared_task

from . import maintenance

log = logging.getLogger(__name__)


@shared_task
def reap_stuck_jobs():
    counts = maintenance.reap_stuck_jobs()
    if any(counts.values()):
        log.warning("Reaped stuck jobs: %s", counts)
    return counts


@shared_task
def delete_old_attachments():
    deleted = maintenance.delete_old_attachments()
    log.info("Deleted %d old attachments", deleted)
    return deleted
