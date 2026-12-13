"""A saved view may be placed on the user's OPDS start pages."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Add SettingsBrowser.opds_start."""

    dependencies = [("codex", "0064_metron_list_vocabulary")]

    operations = [
        migrations.AddField(
            model_name="settingsbrowser",
            name="opds_start",
            field=models.BooleanField(default=False),
        ),
    ]
