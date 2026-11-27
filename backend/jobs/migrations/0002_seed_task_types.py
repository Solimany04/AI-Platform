"""
Data migration: the task types the platform offers. Running migrations on
a fresh database (or in tests) creates them, so no manual setup is needed.
"""

from django.db import migrations

TASK_TYPES = [
    {
        "slug": "quiz",
        "name": "Quiz",
        "description": "Turns written quiz questions into Telegram quiz polls with your local model (R-11).",
        "requires_script": True,
    },
]


def seed(apps, schema_editor):
    TaskType = apps.get_model("jobs", "TaskType")
    for row in TASK_TYPES:
        TaskType.objects.update_or_create(slug=row["slug"], defaults=row)


def unseed(apps, schema_editor):
    apps.get_model("jobs", "TaskType").objects.filter(slug__in=[r["slug"] for r in TASK_TYPES]).delete()


class Migration(migrations.Migration):
    dependencies = [("jobs", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
