from django.db import migrations


GROUP_NAME = 'Gestori costumi'
PERM_CODENAME = 'gestisce_costumi'


def create_gestori_group(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    User = apps.get_model('auth', 'User')
    ContentType = apps.get_model('contenttypes', 'ContentType')

    # Content types are normally created in post_migrate; ensure one exists here.
    ct, _ = ContentType.objects.get_or_create(
        app_label='wardrobe',
        model='inventario',
    )
    perm, _ = Permission.objects.get_or_create(
        content_type=ct,
        codename=PERM_CODENAME,
        defaults={
            'name': 'Può gestire costumi, foto, stock, categorie e prenotazioni',
        },
    )

    group, _ = Group.objects.get_or_create(name=GROUP_NAME)
    group.permissions.add(perm)

    # Preserve current behaviour: every existing user can still manage costumes.
    for user in User.objects.all().iterator():
        user.groups.add(group)


def remove_gestori_group(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Group.objects.filter(name=GROUP_NAME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('wardrobe', '0010_fotocostume_multi_foto'),
        ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0002_remove_content_type_name'),
    ]

    operations = [
        migrations.RunPython(create_gestori_group, remove_gestori_group),
    ]
