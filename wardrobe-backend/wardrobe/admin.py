from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.html import format_html

from .immagine import ImagePrepareError, prepare_costume_image
from .models import (
    Categoria,
    FotoCostume,
    Inventario,
    InventarioTaglia,
    Lista,
    MovimentoPrestito,
    Prenotazione,
    Tag,
    VoceLista,
)
from .permissions import (
    AMMINISTRATORI_GROUP,
    COLLABORATORI_GROUP,
    GESTORI_COSTUMI_GROUP,
    get_user_role_label,
)


# ---------------------------------------------------------------------------
# Users: prefer in-app Utenti page; Django admin remains for staff/superuser
# ---------------------------------------------------------------------------

admin.site.unregister(User)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        'username',
        'email',
        'is_staff',
        'is_superuser',
        'ruolo_app',
        'is_active',
    )
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'groups')
    filter_horizontal = ('groups', 'user_permissions')

    # Enrich the built-in Permissions fieldset description for wardrobe roles.
    fieldsets = []
    for name, opts in DjangoUserAdmin.fieldsets:
        opts = dict(opts)
        if name == 'Permissions':
            opts['description'] = (
                f'Ruoli app (un gruppo per utente): '
                f'«{AMMINISTRATORI_GROUP}» (gestione utenti + costumi), '
                f'«{GESTORI_COSTUMI_GROUP}», «{COLLABORATORI_GROUP}» (solo lettura catalogo + '
                f'proprie liste).<br>'
                f'Preferisci la pagina <strong>Utenti</strong> nell’app per creare/modificare '
                f'utenti non-staff. Staff/Superuser restano gestibili solo da qui.'
            )
        fieldsets.append((name, opts))
    fieldsets = tuple(fieldsets)

    @admin.display(description='Ruolo app')
    def ruolo_app(self, obj: User) -> str:
        return get_user_role_label(obj)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('slug', 'nome', 'ordine', 'creata_il', 'aggiornata_il')
    search_fields = ('slug', 'nome')
    ordering = ('ordine', 'nome', 'slug')
    prepopulated_fields = {'slug': ('nome',)}


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('nome', 'costumi_count', 'creata_il', 'aggiornata_il')
    search_fields = ('nome',)
    ordering = ('nome',)

    @admin.display(description='Costumi')
    def costumi_count(self, obj: Tag) -> int:
        return obj.costumi.count()


class InventarioTagliaInline(admin.TabularInline):
    model = InventarioTaglia
    extra = 1
    min_num = 0


class MovimentoPrestitoInline(admin.TabularInline):
    model = MovimentoPrestito
    extra = 0
    can_delete = False
    readonly_fields = (
        'stato',
        'ente',
        'data_inizio',
        'data_fine',
        'indeterminato',
        'note',
        'registrato_da',
        'registrato_il',
    )
    ordering = ('-registrato_il', '-id')

    def has_add_permission(self, request, obj=None):
        return False


class FotoCostumeInlineForm(forms.ModelForm):
    immagine_upload = forms.FileField(
        required=False,
        label='Carica / sostituisci',
        help_text='JPEG, PNG o WebP. Foto grandi vengono ridimensionate automaticamente.',
    )

    class Meta:
        model = FotoCostume
        fields = ('ordine',)

    def save(self, commit=True):
        instance = super().save(commit=False)
        uploaded = self.cleaned_data.get('immagine_upload')
        if uploaded:
            content_type = (uploaded.content_type or '').lower()
            try:
                data, content_type = prepare_costume_image(uploaded.read(), content_type)
            except ImagePrepareError as exc:
                raise forms.ValidationError(str(exc)) from exc
            instance.immagine = data
            instance.immagine_content_type = content_type
        elif not instance.pk:
            raise forms.ValidationError('Carica un’immagine per la nuova foto.')
        if commit:
            instance.save()
        return instance


class FotoCostumeInline(admin.TabularInline):
    model = FotoCostume
    form = FotoCostumeInlineForm
    extra = 0
    fields = ('anteprima', 'ordine', 'immagine_upload', 'caricata_il')
    readonly_fields = ('anteprima', 'caricata_il')
    ordering = ('ordine', 'id')

    @admin.display(description='Anteprima')
    def anteprima(self, obj: FotoCostume):
        if not obj.pk or obj.immagine is None:
            return '—'
        import base64
        b64 = base64.b64encode(bytes(obj.immagine)).decode('ascii')
        mime = obj.immagine_content_type or 'image/jpeg'
        return format_html(
            '<img src="data:{};base64,{}" style="max-height:80px;max-width:120px;" />',
            mime,
            b64,
        )


class InventarioAdminForm(forms.ModelForm):
    """Accetta il codice armadio prima della normalizzazione (spazi, minuscole)."""

    codice_armadio = forms.CharField(
        required=False,
        max_length=32,
        label='Codice armadio',
        help_text='Due caratteri alfanumerici, ad esempio AA, AB o A1. Facoltativo e non univoco.',
    )
    luogo_custodia = forms.CharField(
        required=False,
        max_length=200,
        label='Luogo di custodia',
        help_text='Chiesa o altro luogo in cui si trova l’armadio. Facoltativo.',
    )

    class Meta:
        model = Inventario
        fields = '__all__'

    def clean_codice_armadio(self):
        try:
            return Inventario.normalize_codice_armadio(self.cleaned_data.get('codice_armadio'))
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc

    def clean_luogo_custodia(self):
        return Inventario.normalize_luogo_custodia(self.cleaned_data.get('luogo_custodia'))


@admin.register(Inventario)
class InventarioAdmin(admin.ModelAdmin):
    form = InventarioAdminForm
    inlines = [InventarioTagliaInline, FotoCostumeInline, MovimentoPrestitoInline]
    list_display = (
        'codice',
        'codice_armadio',
        'luogo_custodia',
        'nome',
        'categoria',
        'stato_prestito',
        'prestito_ente',
        'stock_display',
        'disponibile_display',
        'foto_count_display',
        'tags_display',
    )
    list_filter = ('categoria', 'stato_prestito', 'tags')
    search_fields = (
        'codice',
        'codice_armadio',
        'luogo_custodia',
        'nome',
        'descrizione',
        'prestito_ente',
        'tags__nome',
    )
    ordering = ('codice',)
    filter_horizontal = ('tags',)
    fieldsets = (
        ('Identità', {
            'fields': ('codice', 'nome', 'descrizione'),
        }),
        ('Custodia', {
            'fields': ('codice_armadio', 'luogo_custodia'),
        }),
        ('Classificazione', {
            'fields': ('categoria', 'tags'),
        }),
        ('Provenienza / prestito', {
            'fields': (
                'stato_prestito',
                'prestito_ente',
                'prestito_data_inizio',
                'prestito_data_fine',
                'prestito_indeterminato',
                'prestito_note',
            ),
        }),
    )

    @admin.display(description='Stock')
    def stock_display(self, obj: Inventario) -> str:
        rows = list(obj.stock_taglie.all())
        if not rows:
            return '—'
        return ' · '.join(f'{r.taglia}×{r.quantita}' for r in rows)

    @admin.display(boolean=True, description='Disponibile')
    def disponibile_display(self, obj: Inventario) -> bool:
        return obj.disponibile

    @admin.display(description='Foto')
    def foto_count_display(self, obj: Inventario) -> int:
        return obj.foto.count()

    @admin.display(description='Tag')
    def tags_display(self, obj: Inventario) -> str:
        names = list(obj.tags.values_list('nome', flat=True))
        return ', '.join(names) if names else '—'


@admin.register(MovimentoPrestito)
class MovimentoPrestitoAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'costume',
        'stato',
        'ente',
        'data_inizio',
        'data_fine',
        'indeterminato',
        'registrato_da',
        'registrato_il',
    )
    list_filter = ('stato', 'indeterminato', 'registrato_il')
    search_fields = (
        'costume__codice',
        'costume__nome',
        'ente',
        'note',
        'registrato_da__username',
    )
    ordering = ('-registrato_il', '-id')
    autocomplete_fields = ('costume', 'registrato_da')
    readonly_fields = ('registrato_il',)


@admin.register(FotoCostume)
class FotoCostumeAdmin(admin.ModelAdmin):
    list_display = ('id', 'costume', 'ordine', 'is_principale_display', 'caricata_il')
    list_filter = ('ordine',)
    search_fields = ('costume__codice', 'costume__nome')
    ordering = ('costume_id', 'ordine', 'id')
    autocomplete_fields = ('costume',)
    readonly_fields = ('caricata_il', 'anteprima')

    @admin.display(boolean=True, description='Principale')
    def is_principale_display(self, obj: FotoCostume) -> bool:
        return obj.ordine == 0

    @admin.display(description='Anteprima')
    def anteprima(self, obj: FotoCostume):
        if not obj.pk or obj.immagine is None:
            return '—'
        import base64
        b64 = base64.b64encode(bytes(obj.immagine)).decode('ascii')
        mime = obj.immagine_content_type or 'image/jpeg'
        return format_html(
            '<img src="data:{};base64,{}" style="max-height:160px;max-width:240px;" />',
            mime,
            b64,
        )


@admin.register(Prenotazione)
class PrenotazioneAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'costume',
        'taglia',
        'data_inizio',
        'data_fine',
        'stato',
        'creata_da',
        'creata_il',
    )
    list_filter = ('stato', 'taglia', 'data_inizio')
    search_fields = ('costume__codice', 'costume__nome', 'note', 'creata_da__username')
    ordering = ('-data_inizio', '-id')
    autocomplete_fields = ('costume', 'creata_da')
    readonly_fields = ('creata_il',)


class VoceListaInline(admin.TabularInline):
    model = VoceLista
    extra = 0
    autocomplete_fields = ('costume',)
    ordering = ('ordine', 'id')


@admin.register(Lista)
class ListaAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'nome',
        'data_inizio',
        'data_fine',
        'creata_da',
        'voci_count',
        'creata_il',
        'aggiornata_il',
    )
    search_fields = ('nome', 'note', 'creata_da__username')
    ordering = ('-aggiornata_il', '-id')
    autocomplete_fields = ('creata_da',)
    readonly_fields = ('creata_il', 'aggiornata_il')
    inlines = [VoceListaInline]

    @admin.display(description='Voci')
    def voci_count(self, obj: Lista) -> int:
        return obj.voci.count()


@admin.register(VoceLista)
class VoceListaAdmin(admin.ModelAdmin):
    list_display = ('id', 'lista', 'costume', 'taglia', 'personaggio', 'ordine')
    list_filter = ('taglia',)
    search_fields = (
        'lista__nome',
        'costume__codice',
        'costume__nome',
        'personaggio',
    )
    ordering = ('lista_id', 'ordine', 'id')
    autocomplete_fields = ('lista', 'costume')
