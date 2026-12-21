"""
A folder's reader settings are deleted with the folder.

``SettingsReader.folder`` was ``SET_NULL``, so a folder delete turned its
reader rows into global-scope rows: a collision with the owner's global
row that failed the delete, or a silent new global row. ``on_delete`` is
enforced by Django, not SQLite, so the schema does not change.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Cascade SettingsReader.folder like the other scope FKs."""

    dependencies = [("codex", "0065_settingsbrowser_opds_start")]

    operations = [
        migrations.AlterField(
            model_name="settingsreader",
            name="folder",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                to="codex.folder",
            ),
        ),
    ]
