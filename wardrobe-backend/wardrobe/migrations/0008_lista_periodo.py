# Generated manually for Lista event period dates

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('wardrobe', '0007_lista'),
    ]

    operations = [
        migrations.AddField(
            model_name='lista',
            name='data_inizio',
            field=models.DateField(
                blank=True,
                help_text='Inizio periodo evento/spettacolo (opzionale)',
                null=True,
            ),
        ),
        migrations.AddField(
            model_name='lista',
            name='data_fine',
            field=models.DateField(
                blank=True,
                help_text='Fine periodo evento/spettacolo (opzionale)',
                null=True,
            ),
        ),
    ]
