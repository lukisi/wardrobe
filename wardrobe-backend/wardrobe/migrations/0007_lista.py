# Generated manually for Lista / VoceLista

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('wardrobe', '0006_remove_ultimo_utilizzo'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Lista',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nome', models.CharField(max_length=160)),
                ('note', models.TextField(blank=True, default='')),
                ('creata_il', models.DateTimeField(auto_now_add=True)),
                ('aggiornata_il', models.DateTimeField(auto_now=True)),
                ('creata_da', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='liste_create',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'verbose_name': 'Lista',
                'verbose_name_plural': 'Liste',
                'ordering': ['-aggiornata_il', '-id'],
            },
        ),
        migrations.CreateModel(
            name='VoceLista',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('taglia', models.CharField(
                    blank=True,
                    choices=[('S', 'S'), ('M', 'M'), ('L', 'L'), ('XL', 'XL')],
                    default='',
                    help_text='Opzionale; se presente deve essere una taglia ammessa (S/M/L/XL)',
                    max_length=4,
                )),
                ('personaggio', models.CharField(
                    blank=True,
                    default='',
                    help_text='Memo libero: personaggio o ruolo assegnato al costume',
                    max_length=160,
                )),
                ('ordine', models.PositiveIntegerField(default=0)),
                ('costume', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='voci_liste',
                    to='wardrobe.inventario',
                )),
                ('lista', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='voci',
                    to='wardrobe.lista',
                )),
            ],
            options={
                'verbose_name': 'Voce lista',
                'verbose_name_plural': 'Voci lista',
                'ordering': ['ordine', 'id'],
            },
        ),
    ]
