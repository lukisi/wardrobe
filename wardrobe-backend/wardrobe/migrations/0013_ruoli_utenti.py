from django.db import migrations


AMMINISTRATORI = 'Amministratori'
GESTORI = 'Gestori costumi'
COLLABORATORI = 'Collaboratori'
PERM_COSTUMI = 'gestisce_costumi'
PERM_UTENTI = 'gestisce_utenti'

# Named accounts from the live app (case-insensitive match).
ADMINISTRATORI_USERNAMES = ('frank', 'luca')
STAFF_ALSO_ADMIN_USERNAMES = ('admin', 'grokbot')


def _inventario_content_type(apps):
    ContentType = apps.get_model('contenttypes', 'ContentType')
    ct, _ = ContentType.objects.get_or_create(
        app_label='wardrobe',
        model='inventario',
    )
    return ct


def _ensure_permission(apps, codename, name):
    Permission = apps.get_model('auth', 'Permission')
    ct = _inventario_content_type(apps)
    perm, _ = Permission.objects.get_or_create(
        content_type=ct,
        codename=codename,
        defaults={'name': name},
    )
    if perm.name != name:
        perm.name = name
        perm.save(update_fields=['name'])
    return perm


def create_ruoli(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('auth', 'User')

    perm_costumi = _ensure_permission(
        apps,
        PERM_COSTUMI,
        'Può gestire costumi, foto, stock, categorie e prenotazioni',
    )
    perm_utenti = _ensure_permission(
        apps,
        PERM_UTENTI,
        "Può gestire utenti e ruoli dell'applicazione",
    )

    amministratori, _ = Group.objects.get_or_create(name=AMMINISTRATORI)
    amministratori.permissions.add(perm_costumi, perm_utenti)

    gestori, _ = Group.objects.get_or_create(name=GESTORI)
    gestori.permissions.add(perm_costumi)

    collaboratori, _ = Group.objects.get_or_create(name=COLLABORATORI)
    # Collaboratori: no management permissions (view catalog + own lists).

    def add_as_amministratore(user):
        user.groups.remove(gestori)
        user.groups.remove(collaboratori)
        user.groups.add(amministratori)

    for username in ADMINISTRATORI_USERNAMES:
        for user in User.objects.filter(username__iexact=username):
            add_as_amministratore(user)

    for username in STAFF_ALSO_ADMIN_USERNAMES:
        for user in User.objects.filter(username__iexact=username):
            # Keep staff/superuser flags; also join Amministratori (one role group).
            add_as_amministratore(user)

    # Everyone else keeps existing Gestori membership (no rights lost).
    # Users not in any role group remain effectively Collaboratore.


def reverse_ruoli(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')

    Group.objects.filter(name__in=(AMMINISTRATORI, COLLABORATORI)).delete()
    Permission.objects.filter(
        content_type__app_label='wardrobe',
        codename=PERM_UTENTI,
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('wardrobe', '0012_prestito_e_tags'),
        ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0002_remove_content_type_name'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='inventario',
            options={
                'ordering': ['codice'],
                'permissions': [
                    (
                        'gestisce_costumi',
                        'Può gestire costumi, foto, stock, categorie e prenotazioni',
                    ),
                    (
                        'gestisce_utenti',
                        "Può gestire utenti e ruoli dell'applicazione",
                    ),
                ],
                'verbose_name': 'Costume',
                'verbose_name_plural': 'Costumi',
            },
        ),
        migrations.RunPython(create_ruoli, reverse_ruoli),
    ]
