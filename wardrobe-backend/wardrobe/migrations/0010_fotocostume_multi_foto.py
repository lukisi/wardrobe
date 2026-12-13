from django.db import migrations, models
import django.db.models.deletion


def migrate_immagini_to_foto(apps, schema_editor):
    """Copy each Inventario.immagine blob into FotoCostume ordine=0 (no data loss)."""
    Inventario = apps.get_model('wardrobe', 'Inventario')
    FotoCostume = apps.get_model('wardrobe', 'FotoCostume')

    # Only rows that still have the legacy blob columns (migration mid-state).
    qs = Inventario.objects.all().only(
        'id',
        'immagine',
        'immagine_content_type',
    )
    for costume in qs.iterator():
        blob = costume.immagine
        if blob is None:
            continue
        # memoryview / bytes
        data = bytes(blob)
        if not data:
            continue
        FotoCostume.objects.create(
            costume_id=costume.id,
            immagine=data,
            immagine_content_type=costume.immagine_content_type or 'image/jpeg',
            ordine=0,
        )


def noop_reverse(apps, schema_editor):
    # Reverse would require restoring blobs onto Inventario; skip (fields removed next).
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('wardrobe', '0009_categoria_dinamica'),
    ]

    operations = [
        migrations.CreateModel(
            name='FotoCostume',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('immagine', models.BinaryField(editable=False, help_text='Blob binario dell’immagine')),
                (
                    'immagine_content_type',
                    models.CharField(
                        blank=True,
                        default='image/jpeg',
                        help_text='MIME type dell’immagine (es. image/jpeg)',
                        max_length=64,
                    ),
                ),
                (
                    'ordine',
                    models.PositiveIntegerField(
                        default=0,
                        help_text='0 = foto principale (usata in lista/thumbnail)',
                    ),
                ),
                ('caricata_il', models.DateTimeField(auto_now_add=True)),
                (
                    'costume',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='foto',
                        to='wardrobe.inventario',
                    ),
                ),
            ],
            options={
                'verbose_name': 'Foto costume',
                'verbose_name_plural': 'Foto costumi',
                'ordering': ['ordine', 'id'],
            },
        ),
        migrations.AddIndex(
            model_name='fotocostume',
            index=models.Index(fields=['costume', 'ordine'], name='wardrobe_fo_costume_8e8b03_idx'),
        ),
        migrations.RunPython(migrate_immagini_to_foto, noop_reverse),
        migrations.RemoveField(
            model_name='inventario',
            name='immagine',
        ),
        migrations.RemoveField(
            model_name='inventario',
            name='immagine_content_type',
        ),
        migrations.AlterModelOptions(
            name='inventario',
            options={
                'ordering': ['codice'],
                'permissions': [
                    (
                        'gestisce_costumi',
                        'Può gestire costumi, foto, stock, categorie e prenotazioni',
                    ),
                ],
                'verbose_name': 'Costume',
                'verbose_name_plural': 'Costumi',
            },
        ),
    ]
