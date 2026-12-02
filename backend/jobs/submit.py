"""
Creating a quiz job, the same way for the website and for Telegram (D-27).
Callers check the input first (inputs.count_questions).
"""

import hashlib

from django.db import transaction

from .models import Attachment, Job


def create_quiz_job(user, task_type, script, text: str, question_count: int, original_name: str,
                    source=Job.Source.WEB, reply_chat_id=None, destinations=(), params=None):
    content = text.encode()
    with transaction.atomic():
        job = Job.objects.create(
            user=user,
            task_type=task_type,
            script=script,
            source=source,
            reply_chat_id=reply_chat_id,
            params={"question_count": question_count, **(params or {})},
        )
        Attachment.objects.create(
            job=job,
            kind=Attachment.Kind.QUIZ_SOURCE,
            content=content,
            original_name=original_name[:255],
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )
        # Imported here: destinations depends on jobs, not the other way round.
        from destinations.models import Delivery

        for destination in destinations:
            Delivery.objects.create(job=job, destination=destination)
        plural = "" if question_count == 1 else "s"
        where = {Job.Source.TELEGRAM: " from Telegram", Job.Source.API: " from the API"}.get(source, "")
        job.log(f"Queued{where} with {question_count} question{plural}. Waiting for your PC worker.")
    return job
