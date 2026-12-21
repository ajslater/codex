"""
Page bookmarks.

A ``Bookmark`` is one user's mark on one page of a comic, with an optional
name. The table takes the name ``codex_bookmark``, which the read state table
had until 0067; 0067 moved that table's indexes off their old names first,
so nothing here collides with them.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import codex.models.fields


class Migration(migrations.Migration):
    """Add the Bookmark model."""

    dependencies = [
        ("codex", "0067_read_state"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Bookmark",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("page", models.PositiveSmallIntegerField()),
                (
                    "name",
                    codex.models.fields.CleaningCharField(
                        blank=True, default="", max_length=64
                    ),
                ),
                (
                    "comic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="codex.comic"
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "get_latest_by": "updated_at",
                "abstract": False,
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user", "comic", "page"),
                        name="unique_bookmark_user_comic_page",
                    ),
                ],
            },
        ),
    ]
