from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('wardrobe', '0013_ruoli_utenti'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventario',
            name='codice_armadio',
            field=models.CharField(
                blank=True,
                default='',
                error_messages={
                    'max_length': (
                        'Il codice armadio, se indicato, deve essere di esattamente due '
                        'caratteri alfanumerici (lettere o cifre), ad esempio AA, AB o A1.'
                    ),
                },
                help_text=(
                    'Codice di due caratteri dell’armadio in cui riporre il costume '
                    '(es. AA, AB, A1). Facoltativo e non univoco.'
                ),
                max_length=2,
                verbose_name='Codice armadio',
            ),
        ),
        migrations.AddField(
            model_name='inventario',
            name='luogo_custodia',
            field=models.CharField(
                blank=True,
                default='',
                help_text=(
                    'Dove si trova l’armadio: una chiesa oppure un altro luogo '
                    '(es. casa di Francesco). Facoltativo, senza valore predefinito.'
                ),
                max_length=200,
                verbose_name='Luogo di custodia',
            ),
        ),
    ]
