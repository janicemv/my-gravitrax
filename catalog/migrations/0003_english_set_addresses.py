from django.db import migrations

# Set addresses used to start with the category's Portuguese name. Renaming them here,
# before the catalog is loaded again, keeps the quantities that people saved.
CATEGORIES = {
    "starter-e-action-sets": "starter-and-action-sets",
    "extensoes": "extensions",
    "elementos": "elements",
    "acessorios": "accessories",
}


def rename(apps, names):
    SetCategory = apps.get_model("catalog", "SetCategory")
    for old, new in names.items():
        category = SetCategory.objects.filter(slug=old).first()
        if category is None:
            continue
        for item in category.sets.filter(slug__startswith=f"{old}-"):
            item.slug = new + item.slug.removeprefix(old)
            item.save(update_fields=["slug"])
        category.slug = new
        category.save(update_fields=["slug"])


def to_english(apps, schema_editor):
    rename(apps, CATEGORIES)


def to_portuguese(apps, schema_editor):
    rename(apps, {new: old for old, new in CATEGORIES.items()})


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_track_photo_and_note_links"),
    ]

    operations = [migrations.RunPython(to_english, to_portuguese)]
