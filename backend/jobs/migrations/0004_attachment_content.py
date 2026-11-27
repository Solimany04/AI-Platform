"""Move job input files from disk into the database (D-23).

The free host wipes its disk on restart, so the bytes now live in
Attachment.content. Files already on a local disk are copied across;
a missing file leaves the content empty.
"""

from django.db import migrations, models


def copy_files_into_db(apps, schema_editor):
    Attachment = apps.get_model("jobs", "Attachment")
    for attachment in Attachment.objects.exclude(file=""):
        try:
            with attachment.file.open("rb") as f:
                attachment.content = f.read()
        except FileNotFoundError:
            continue
        attachment.save(update_fields=["content"])


class Migration(migrations.Migration):
    dependencies = [("jobs", "0003_result")]

    operations = [
        migrations.AddField(
            model_name="attachment",
            name="content",
            field=models.BinaryField(default=b""),
            preserve_default=False,
        ),
        migrations.RunPython(copy_files_into_db, migrations.RunPython.noop),
        migrations.RemoveField(model_name="attachment", name="file"),
    ]
