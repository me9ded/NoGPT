"""Seed the languages supported by comparisons.engine.languages.LANGUAGES.

The list is inlined (not imported) so this migration stays reproducible even
if the engine registry changes later.
"""

from django.db import migrations

LANGUAGES = [
    ("python", "Python"),
    ("javascript", "JavaScript"),
    ("java", "Java"),
    ("c", "C"),
    ("cpp", "C++"),
    ("text", "Plain text / other"),
]


def seed(apps, schema_editor):
    Language = apps.get_model("submissions", "Language")
    for slug, name in LANGUAGES:
        Language.objects.update_or_create(slug=slug, defaults={"name": name, "is_active": True})


def unseed(apps, schema_editor):
    Language = apps.get_model("submissions", "Language")
    Language.objects.filter(slug__in=[slug for slug, _ in LANGUAGES], submissions__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("submissions", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
