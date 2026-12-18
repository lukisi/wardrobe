import re

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.db.models.functions import Lower
from django.utils.text import slugify

# Due caratteri: lettere A-Z oppure cifre. Esempi validi: AA, AB, A1.
CODICE_ARMADIO_RE = re.compile(r'^[A-Z0-9]{2}$')
CODICE_ARMADIO_NON_VALIDO = (
    'Il codice armadio, se indicato, deve essere di esattamente due caratteri '
    'alfanumerici (lettere o cifre), ad esempio AA, AB o A1.'
)


class Categoria(models.Model):
    """Categoria dinamica dell'inventario costumi."""

    slug = models.SlugField(
        max_length=32,
        unique=True,
        help_text='Chiave stabile usata in Inventario.categoria',
    )
    nome = models.CharField(
        max_length=80,
        help_text='Etichetta mostrata in UI',
    )
    ordine = models.PositiveIntegerField(default=0)
    creata_il = models.DateTimeField(auto_now_add=True)
    aggiornata_il = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Categoria'
        verbose_name_plural = 'Categorie'
        ordering = ['ordine', 'nome', 'slug']

    def __str__(self):
        return self.nome

    @staticmethod
    def slug_from_nome(nome: str) -> str:
        base = slugify(nome, allow_unicode=False).replace('-', '_')[:32].strip('_')
        return base or 'categoria'

    def clean(self):
        nome = (self.nome or '').strip()
        if not nome:
            raise ValidationError({'nome': 'Il nome della categoria è obbligatorio'})
        self.nome = nome
        if not self.slug:
            self.slug = self.slug_from_nome(nome)


class Tag(models.Model):
    """Etichetta libera per costumi (non confondere con le taglie S/M/L/XL)."""

    NOME_MAX_LENGTH = 64
    NOMI_RISERVATI_TAGLIA = frozenset({'s', 'm', 'l', 'xl'})

    nome = models.CharField(max_length=NOME_MAX_LENGTH)
    creata_il = models.DateTimeField(auto_now_add=True)
    aggiornata_il = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tag'
        verbose_name_plural = 'Tag'
        ordering = ['nome']
        constraints = [
            models.UniqueConstraint(
                Lower('nome'),
                name='uniq_tag_nome_ci',
            ),
        ]

    def __str__(self):
        return self.nome

    def clean(self):
        nome = (self.nome or '').strip()
        if not nome:
            raise ValidationError({'nome': 'Il nome del tag è obbligatorio'})
        if nome.casefold() in self.NOMI_RISERVATI_TAGLIA:
            raise ValidationError({
                'nome': 'Le taglie (S/M/L/XL) non sono tag: usa lo stock per taglia.',
            })
        self.nome = nome

    @classmethod
    def find_by_nome(cls, nome: str):
        cleaned = (nome or '').strip()
        if not cleaned:
            return None
        return cls.objects.filter(nome__iexact=cleaned).first()


class Inventario(models.Model):
    CODICE_ARMADIO_NON_VALIDO = CODICE_ARMADIO_NON_VALIDO

    # Valori storici (pre-Categoria dinamica); tenuti per seed/migrazioni/test.
    class Categoria(models.TextChoices):
        PRESEPE_VIVENTE = 'presepe_vivente', 'Presepe Vivente'
        PROFETI = 'profeti', 'Profeti'
        SANTI = 'santi', 'Santi'
        APOSTOLI = 'apostoli', 'Apostoli'

    class StatoPrestito(models.TextChoices):
        PROPRIETA = 'proprieta', 'Di proprietà'
        AFFIDATO = 'affidato', 'Affidato a noi'
        PRESTATO = 'prestato', 'Prestato ad altri'

    TAGLIE_AMMESSE = ('S', 'M', 'L', 'XL')
    IMMAGINE_CONTENT_TYPES = ('image/jpeg', 'image/png', 'image/webp')
    IMMAGINE_MAX_BYTES = 2 * 1024 * 1024

    codice = models.CharField(
        max_length=5,
        unique=True,
        help_text='Codice articolo (esattamente 5 caratteri)',
    )
    codice_armadio = models.CharField(
        max_length=2,
        blank=True,
        default='',
        verbose_name='Codice armadio',
        help_text=(
            'Codice di due caratteri dell’armadio in cui riporre il costume '
            '(es. AA, AB, A1). Facoltativo e non univoco.'
        ),
        error_messages={'max_length': CODICE_ARMADIO_NON_VALIDO},
    )
    luogo_custodia = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name='Luogo di custodia',
        help_text=(
            'Dove si trova l’armadio: una chiesa oppure un altro luogo '
            '(es. casa di Francesco). Facoltativo, senza valore predefinito.'
        ),
    )
    nome = models.CharField(
        max_length=120,
        help_text='Nome del costume',
    )
    descrizione = models.TextField(
        blank=True,
        default='',
        help_text='Descrizione dettagliata del costume',
    )
    categoria = models.CharField(
        max_length=32,
        db_index=True,
        help_text='Slug della categoria (tabella Categoria)',
    )
    stato_prestito = models.CharField(
        max_length=16,
        choices=StatoPrestito.choices,
        default=StatoPrestito.PROPRIETA,
        db_index=True,
        help_text='Provenienza / prestito corrente',
    )
    prestito_ente = models.CharField(
        max_length=200,
        blank=True,
        default='',
        help_text='Ente o persona (affidante o affidatario)',
    )
    prestito_data_inizio = models.DateField(null=True, blank=True)
    prestito_data_fine = models.DateField(
        null=True,
        blank=True,
        help_text='Vuoto se a tempo indeterminato',
    )
    prestito_indeterminato = models.BooleanField(
        default=False,
        help_text='True = a tempo indeterminato (senza data fine)',
    )
    prestito_note = models.TextField(blank=True, default='')
    tags = models.ManyToManyField(
        Tag,
        blank=True,
        related_name='costumi',
    )

    class Meta:
        verbose_name = 'Costume'
        verbose_name_plural = 'Costumi'
        ordering = ['codice']
        indexes = [
            models.Index(fields=['nome']),
            models.Index(fields=['stato_prestito']),
        ]
        permissions = [
            (
                'gestisce_costumi',
                'Può gestire costumi, foto, stock, categorie e prenotazioni',
            ),
            (
                'gestisce_utenti',
                'Può gestire utenti e ruoli dell\'applicazione',
            ),
        ]

    def __str__(self):
        return f'{self.codice} - {self.nome}'

    @property
    def disponibile(self) -> bool:
        annotated = getattr(self, '_stock_totale', None)
        if annotated is not None:
            return annotated > 0
        total = self.stock_taglie.aggregate(s=Sum('quantita'))['s']
        return bool(total and total > 0)

    @property
    def has_immagine(self) -> bool:
        annotated = getattr(self, '_has_immagine', None)
        if annotated is not None:
            return bool(annotated)
        return self.foto.exists()

    def foto_principale(self):
        """Prima foto (ordine minimo), o None."""
        prefetched = getattr(self, '_prefetched_objects_cache', None)
        if prefetched is not None and 'foto' in prefetched:
            fotos = list(self.foto.all())
            return fotos[0] if fotos else None
        return self.foto.order_by('ordine', 'id').first()

    @staticmethod
    def normalize_codice_armadio(value) -> str:
        raw = '' if value is None else str(value).strip().upper()
        if raw and not CODICE_ARMADIO_RE.fullmatch(raw):
            raise ValidationError({'codice_armadio': CODICE_ARMADIO_NON_VALIDO})
        return raw

    @staticmethod
    def normalize_luogo_custodia(value) -> str:
        return '' if value is None else str(value).strip()

    @classmethod
    def luoghi_custodia_suggerimenti(cls) -> list[str]:
        """Luoghi già usati, senza vuoti e senza duplicati (maiuscole/minuscole)."""
        buckets: dict[str, dict[str, int]] = {}
        for raw in cls.objects.exclude(luogo_custodia='').values_list(
            'luogo_custodia', flat=True,
        ):
            text = (raw or '').strip()
            if not text:
                continue
            counts = buckets.setdefault(text.casefold(), {})
            counts[text] = counts.get(text, 0) + 1
        chosen = [
            sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
            for counts in buckets.values()
        ]
        chosen.sort(key=str.casefold)
        return chosen

    def clean(self):
        self.codice_armadio = self.normalize_codice_armadio(self.codice_armadio)
        self.luogo_custodia = self.normalize_luogo_custodia(self.luogo_custodia)
        if len(self.codice) != 5:
            raise ValidationError({'codice': 'Il codice deve essere esattamente di 5 caratteri'})
        self._validate_prestito_fields()

    def _validate_prestito_fields(self):
        errors = {}
        stato = self.stato_prestito or self.StatoPrestito.PROPRIETA
        ente = (self.prestito_ente or '').strip()
        self.prestito_ente = ente
        self.prestito_note = (self.prestito_note or '').strip()

        if stato == self.StatoPrestito.PROPRIETA:
            # Di proprietà: campi prestito opzionali / tipicamente vuoti.
            if self.prestito_indeterminato and self.prestito_data_fine:
                errors['prestito_data_fine'] = (
                    'Con «a tempo indeterminato» non impostare la data fine'
                )
        else:
            if not ente:
                errors['prestito_ente'] = 'Indica ente o persona'
            if self.prestito_indeterminato:
                if self.prestito_data_fine:
                    errors['prestito_data_fine'] = (
                        'Con «a tempo indeterminato» non impostare la data fine'
                    )
                self.prestito_data_fine = None
            elif (
                self.prestito_data_inizio
                and self.prestito_data_fine
                and self.prestito_data_inizio > self.prestito_data_fine
            ):
                errors['prestito_data_fine'] = 'La data fine deve essere ≥ data inizio'

        if errors:
            raise ValidationError(errors)

    def snapshot_prestito(self) -> dict:
        return {
            'stato': self.stato_prestito,
            'ente': (self.prestito_ente or '').strip(),
            'data_inizio': self.prestito_data_inizio,
            'data_fine': self.prestito_data_fine,
            'indeterminato': bool(self.prestito_indeterminato),
            'note': (self.prestito_note or '').strip(),
        }


class FotoCostume(models.Model):
    """Foto associate a un costume (blob in DB). ordine=0 è la principale."""

    costume = models.ForeignKey(
        Inventario,
        on_delete=models.CASCADE,
        related_name='foto',
    )
    immagine = models.BinaryField(
        editable=False,
        help_text='Blob binario dell’immagine',
    )
    immagine_content_type = models.CharField(
        max_length=64,
        blank=True,
        default='image/jpeg',
        help_text='MIME type dell’immagine (es. image/jpeg)',
    )
    ordine = models.PositiveIntegerField(
        default=0,
        help_text='0 = foto principale (usata in lista/thumbnail)',
    )
    caricata_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Foto costume'
        verbose_name_plural = 'Foto costumi'
        ordering = ['ordine', 'id']
        indexes = [
            models.Index(fields=['costume', 'ordine']),
        ]

    def __str__(self):
        return f'{self.costume.codice} foto#{self.ordine} ({self.pk})'

    @property
    def is_principale(self) -> bool:
        return self.ordine == 0



class MovimentoPrestito(models.Model):
    """Storico cambiamenti di provenienza / prestito su un costume."""

    costume = models.ForeignKey(
        Inventario,
        on_delete=models.CASCADE,
        related_name='movimenti_prestito',
    )
    stato = models.CharField(
        max_length=16,
        choices=Inventario.StatoPrestito.choices,
    )
    ente = models.CharField(max_length=200, blank=True, default='')
    data_inizio = models.DateField(null=True, blank=True)
    data_fine = models.DateField(null=True, blank=True)
    indeterminato = models.BooleanField(default=False)
    note = models.TextField(blank=True, default='')
    registrato_da = models.ForeignKey(
        'auth.User',
        on_delete=models.PROTECT,
        related_name='movimenti_prestito_registrati',
    )
    registrato_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Movimento prestito'
        verbose_name_plural = 'Movimenti prestito'
        ordering = ['-registrato_il', '-id']
        indexes = [
            models.Index(fields=['costume', '-registrato_il']),
        ]

    def __str__(self):
        return f'{self.costume.codice} {self.stato} ({self.registrato_il:%Y-%m-%d})'


class InventarioTaglia(models.Model):
    costume = models.ForeignKey(
        Inventario,
        on_delete=models.CASCADE,
        related_name='stock_taglie',
    )
    taglia = models.CharField(
        max_length=4,
        choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE],
    )
    quantita = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'Stock taglia'
        verbose_name_plural = 'Stock per taglia'
        ordering = ['taglia']
        constraints = [
            models.UniqueConstraint(
                fields=['costume', 'taglia'],
                name='uniq_inventario_taglia',
            ),
        ]

    def __str__(self):
        return f'{self.costume.codice} {self.taglia}×{self.quantita}'

    def clean(self):
        if self.taglia not in Inventario.TAGLIE_AMMESSE:
            raise ValidationError({
                'taglia': f'Taglia non ammessa. Usa {", ".join(Inventario.TAGLIE_AMMESSE)}',
            })


class Prenotazione(models.Model):
    class Stato(models.TextChoices):
        ATTIVA = 'attiva', 'Attiva'
        ANNULLATA = 'annullata', 'Annullata'

    costume = models.ForeignKey(
        Inventario,
        on_delete=models.CASCADE,
        related_name='prenotazioni',
    )
    taglia = models.CharField(
        max_length=4,
        choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE],
    )
    data_inizio = models.DateField()
    data_fine = models.DateField()
    stato = models.CharField(
        max_length=16,
        choices=Stato.choices,
        default=Stato.ATTIVA,
        db_index=True,
    )
    note = models.TextField(blank=True, default='')
    creata_da = models.ForeignKey(
        'auth.User',
        on_delete=models.PROTECT,
        related_name='prenotazioni_create',
    )
    creata_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Prenotazione'
        verbose_name_plural = 'Prenotazioni'
        ordering = ['-data_inizio', '-id']
        indexes = [
            models.Index(fields=['costume', 'taglia', 'stato']),
            models.Index(fields=['data_inizio', 'data_fine']),
        ]

    def __str__(self):
        return (
            f'{self.costume.codice} {self.taglia} '
            f'{self.data_inizio}→{self.data_fine} ({self.stato})'
        )

    def clean(self):
        if self.taglia not in Inventario.TAGLIE_AMMESSE:
            raise ValidationError({
                'taglia': f'Taglia non ammessa. Usa {", ".join(Inventario.TAGLIE_AMMESSE)}',
            })
        if self.data_inizio and self.data_fine and self.data_inizio > self.data_fine:
            raise ValidationError({'data_fine': 'La data fine deve essere ≥ data inizio'})


class Lista(models.Model):
    nome = models.CharField(max_length=160)
    note = models.TextField(blank=True, default='')
    data_inizio = models.DateField(
        null=True,
        blank=True,
        help_text='Inizio periodo evento/spettacolo (opzionale)',
    )
    data_fine = models.DateField(
        null=True,
        blank=True,
        help_text='Fine periodo evento/spettacolo (opzionale)',
    )
    creata_da = models.ForeignKey(
        'auth.User',
        on_delete=models.PROTECT,
        related_name='liste_create',
    )
    creata_il = models.DateTimeField(auto_now_add=True)
    aggiornata_il = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Lista'
        verbose_name_plural = 'Liste'
        ordering = ['-aggiornata_il', '-id']

    def __str__(self):
        return self.nome

    def clean(self):
        if self.data_inizio and self.data_fine and self.data_inizio > self.data_fine:
            raise ValidationError({
                'data_fine': 'La data fine deve essere ≥ data inizio',
            })


class VoceLista(models.Model):
    lista = models.ForeignKey(
        Lista,
        on_delete=models.CASCADE,
        related_name='voci',
    )
    costume = models.ForeignKey(
        Inventario,
        on_delete=models.CASCADE,
        related_name='voci_liste',
    )
    taglia = models.CharField(
        max_length=4,
        blank=True,
        default='',
        choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE],
        help_text='Opzionale; se presente deve essere una taglia ammessa (S/M/L/XL)',
    )
    personaggio = models.CharField(
        max_length=160,
        blank=True,
        default='',
        help_text='Memo libero: personaggio o ruolo assegnato al costume',
    )
    ordine = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'Voce lista'
        verbose_name_plural = 'Voci lista'
        ordering = ['ordine', 'id']

    def __str__(self):
        label = self.personaggio or self.costume.codice
        return f'{self.lista.nome}: {label}'

    def clean(self):
        if self.taglia and self.taglia not in Inventario.TAGLIE_AMMESSE:
            raise ValidationError({
                'taglia': f'Taglia non ammessa. Usa {", ".join(Inventario.TAGLIE_AMMESSE)}',
            })
