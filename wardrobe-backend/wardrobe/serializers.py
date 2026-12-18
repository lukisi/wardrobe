from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Max
from rest_framework import serializers

from .models import (
    CODICE_ARMADIO_NON_VALIDO,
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
from .passwords import generate_readable_password
from .permissions import (
    ROLE_AMMINISTRATORE,
    ROLE_CHOICES,
    count_active_amministratori,
    get_user_role,
    get_user_role_label,
    set_user_role,
    user_can_manage_costumi,
)

UserModel = get_user_model()


class TagliaStockSerializer(serializers.Serializer):
    taglia = serializers.ChoiceField(choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE])
    quantita = serializers.IntegerField(min_value=1)


class TagSerializer(serializers.ModelSerializer):
    count = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = Tag
        fields = [
            'id',
            'nome',
            'count',
            'can_delete',
            'creata_il',
            'aggiornata_il',
        ]
        read_only_fields = fields

    def get_count(self, obj) -> int:
        annotated = getattr(obj, '_costumi_count', None)
        if annotated is not None:
            return int(annotated)
        return obj.costumi.count()

    def get_can_delete(self, obj) -> bool:
        request = self.context.get('request')
        if not request or not user_can_manage_costumi(request.user):
            return False
        return True


class TagWriteSerializer(serializers.Serializer):
    nome = serializers.CharField(max_length=Tag.NOME_MAX_LENGTH)

    def validate_nome(self, value):
        nome = (value or '').strip()
        if not nome:
            raise serializers.ValidationError('Il nome del tag è obbligatorio')
        if nome.casefold() in Tag.NOMI_RISERVATI_TAGLIA:
            raise serializers.ValidationError(
                'Le taglie (S/M/L/XL) non sono tag: usa lo stock per taglia.',
            )
        existing = Tag.find_by_nome(nome)
        if existing and (self.instance is None or existing.pk != self.instance.pk):
            raise serializers.ValidationError('Esiste già un tag con questo nome')
        return nome

    def create(self, validated_data):
        tag = Tag(nome=validated_data['nome'])
        tag.full_clean()
        tag.save()
        return tag

    def update(self, instance, validated_data):
        instance.nome = validated_data['nome']
        instance.full_clean()
        instance.save(update_fields=['nome', 'aggiornata_il'])
        return instance


class TagBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'nome']
        read_only_fields = fields


class FotoCostumeSerializer(serializers.ModelSerializer):
    is_principale = serializers.SerializerMethodField()

    class Meta:
        model = FotoCostume
        fields = [
            'id',
            'ordine',
            'is_principale',
            'caricata_il',
        ]
        read_only_fields = fields

    def get_is_principale(self, obj) -> bool:
        return obj.ordine == 0


class MovimentoPrestitoSerializer(serializers.ModelSerializer):
    registrato_da_username = serializers.CharField(
        source='registrato_da.username',
        read_only=True,
    )
    stato_label = serializers.CharField(source='get_stato_display', read_only=True)

    class Meta:
        model = MovimentoPrestito
        fields = [
            'id',
            'stato',
            'stato_label',
            'ente',
            'data_inizio',
            'data_fine',
            'indeterminato',
            'note',
            'registrato_da',
            'registrato_da_username',
            'registrato_il',
        ]
        read_only_fields = fields


class CostumeSerializer(serializers.ModelSerializer):
    has_immagine = serializers.SerializerMethodField()
    foto = FotoCostumeSerializer(many=True, read_only=True)
    taglie_stock = TagliaStockSerializer(source='stock_taglie', many=True, read_only=True)
    tags = TagBriefSerializer(many=True, read_only=True)
    stato_prestito_label = serializers.CharField(
        source='get_stato_prestito_display',
        read_only=True,
    )
    movimenti_prestito = MovimentoPrestitoSerializer(many=True, read_only=True)

    class Meta:
        model = Inventario
        fields = [
            'id',
            'codice',
            'codice_armadio',
            'luogo_custodia',
            'nome',
            'descrizione',
            'categoria',
            'has_immagine',
            'foto',
            'taglie_stock',
            'tags',
            'stato_prestito',
            'stato_prestito_label',
            'prestito_ente',
            'prestito_data_inizio',
            'prestito_data_fine',
            'prestito_indeterminato',
            'prestito_note',
            'movimenti_prestito',
        ]
        read_only_fields = [
            'id',
            'codice',
            'has_immagine',
            'foto',
            'taglie_stock',
            'tags',
            'stato_prestito_label',
            'movimenti_prestito',
        ]

    def get_has_immagine(self, obj) -> bool:
        annotated = getattr(obj, '_has_immagine', None)
        if annotated is not None:
            return bool(annotated)
        return obj.foto.exists()


class CostumeWriteSerializer(serializers.ModelSerializer):
    taglie_stock = TagliaStockSerializer(many=True, required=False)
    tags = serializers.ListField(
        child=serializers.CharField(max_length=Tag.NOME_MAX_LENGTH),
        required=False,
    )
    codice_armadio = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=32,
        error_messages={'max_length': CODICE_ARMADIO_NON_VALIDO},
    )
    luogo_custodia = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=200,
        error_messages={
            'max_length': 'Il luogo di custodia può avere al massimo 200 caratteri.',
        },
    )

    class Meta:
        model = Inventario
        fields = [
            'nome',
            'descrizione',
            'categoria',
            'codice_armadio',
            'luogo_custodia',
            'taglie_stock',
            'tags',
            'stato_prestito',
            'prestito_ente',
            'prestito_data_inizio',
            'prestito_data_fine',
            'prestito_indeterminato',
            'prestito_note',
        ]

    def validate_codice_armadio(self, value):
        try:
            return Inventario.normalize_codice_armadio(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_luogo_custodia(self, value):
        return Inventario.normalize_luogo_custodia(value)

    def validate_categoria(self, value):
        slug = (value or '').strip()
        if not slug or not Categoria.objects.filter(slug=slug).exists():
            raise serializers.ValidationError(
                'Categoria non valida. Creala dalla sezione Categorie oppure scegline una esistente.'
            )
        return slug

    def validate_taglie_stock(self, value):
        if value is None:
            return []
        seen = set()
        cleaned = []
        for row in value:
            taglia = row['taglia']
            if taglia in seen:
                raise serializers.ValidationError(f'Taglia duplicata: {taglia}')
            seen.add(taglia)
            cleaned.append(row)
        return cleaned

    def validate_tags(self, value):
        if value is None:
            return []
        cleaned = []
        seen = set()
        for raw in value:
            nome = (raw or '').strip()
            if not nome:
                continue
            if nome.casefold() in Tag.NOMI_RISERVATI_TAGLIA:
                raise serializers.ValidationError(
                    'Le taglie (S/M/L/XL) non sono tag: usa lo stock per taglia.',
                )
            key = nome.casefold()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(nome)
        return cleaned

    def validate(self, attrs):
        instance = self.instance
        stato = attrs.get(
            'stato_prestito',
            instance.stato_prestito if instance else Inventario.StatoPrestito.PROPRIETA,
        )
        ente = attrs.get(
            'prestito_ente',
            instance.prestito_ente if instance else '',
        )
        data_inizio = attrs.get(
            'prestito_data_inizio',
            instance.prestito_data_inizio if instance else None,
        )
        data_fine = attrs.get(
            'prestito_data_fine',
            instance.prestito_data_fine if instance else None,
        )
        indeterminato = attrs.get(
            'prestito_indeterminato',
            instance.prestito_indeterminato if instance else False,
        )
        note = attrs.get(
            'prestito_note',
            instance.prestito_note if instance else '',
        )

        probe = Inventario(
            codice=instance.codice if instance else '00000',
            nome=attrs.get('nome', instance.nome if instance else 'x'),
            descrizione=attrs.get('descrizione', instance.descrizione if instance else ''),
            categoria=attrs.get('categoria', instance.categoria if instance else 'x'),
            stato_prestito=stato,
            prestito_ente=ente,
            prestito_data_inizio=data_inizio,
            prestito_data_fine=data_fine,
            prestito_indeterminato=indeterminato,
            prestito_note=note,
        )
        try:
            probe._validate_prestito_fields()
        except DjangoValidationError as exc:
            if hasattr(exc, 'message_dict'):
                raise serializers.ValidationError(exc.message_dict) from exc
            raise serializers.ValidationError({'detail': list(exc.messages)}) from exc

        attrs['prestito_ente'] = probe.prestito_ente
        attrs['prestito_note'] = probe.prestito_note
        attrs['prestito_data_fine'] = probe.prestito_data_fine
        attrs['prestito_indeterminato'] = probe.prestito_indeterminato
        return attrs

    @staticmethod
    def _sync_stock(costume: Inventario, stock_rows: list[dict]) -> None:
        costume.stock_taglie.all().delete()
        InventarioTaglia.objects.bulk_create([
            InventarioTaglia(
                costume=costume,
                taglia=row['taglia'],
                quantita=row['quantita'],
            )
            for row in stock_rows
            if row['quantita'] > 0
        ])

    @staticmethod
    def _resolve_tags(names: list[str]) -> list[Tag]:
        tags: list[Tag] = []
        for nome in names:
            existing = Tag.find_by_nome(nome)
            if existing:
                tags.append(existing)
                continue
            tag = Tag(nome=nome)
            tag.full_clean()
            tag.save()
            tags.append(tag)
        return tags

    @staticmethod
    def _record_movimento_if_changed(
        costume: Inventario,
        before: dict | None,
        user,
    ) -> None:
        if user is None or not getattr(user, 'is_authenticated', False):
            return
        after = costume.snapshot_prestito()
        if before is not None and before == after:
            return
        # Registra anche la creazione se non è di proprietà «vuota»,
        # e ogni cambiamento successivo.
        if before is None and after['stato'] == Inventario.StatoPrestito.PROPRIETA and not after['ente']:
            return
        MovimentoPrestito.objects.create(
            costume=costume,
            stato=after['stato'],
            ente=after['ente'],
            data_inizio=after['data_inizio'],
            data_fine=after['data_fine'],
            indeterminato=after['indeterminato'],
            note=after['note'],
            registrato_da=user,
        )

    def create(self, validated_data):
        stock = validated_data.pop('taglie_stock', [])
        tag_names = validated_data.pop('tags', serializers.empty)
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request else None
        with transaction.atomic():
            item = Inventario.objects.create(**validated_data)
            self._sync_stock(item, stock)
            if tag_names is not serializers.empty:
                item.tags.set(self._resolve_tags(tag_names))
            self._record_movimento_if_changed(item, None, user)
        return item

    def update(self, instance, validated_data):
        stock = validated_data.pop('taglie_stock', serializers.empty)
        tag_names = validated_data.pop('tags', serializers.empty)
        request = self.context.get('request')
        user = getattr(request, 'user', None) if request else None
        before = instance.snapshot_prestito()
        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.full_clean()
            instance.save()
            if stock is not serializers.empty:
                self._sync_stock(instance, stock)
            if tag_names is not serializers.empty:
                instance.tags.set(self._resolve_tags(tag_names))
            self._record_movimento_if_changed(instance, before, user)
        return instance


# Alias retrocompatibili con i nomi usati in Fase 1
InventarioSerializer = CostumeSerializer
InventarioCreateSerializer = CostumeWriteSerializer


class PrenotazioneSerializer(serializers.ModelSerializer):
    costume_codice = serializers.CharField(source='costume.codice', read_only=True)
    costume_nome = serializers.CharField(source='costume.nome', read_only=True)
    creata_da_username = serializers.CharField(source='creata_da.username', read_only=True)

    class Meta:
        model = Prenotazione
        fields = [
            'id',
            'costume',
            'costume_codice',
            'costume_nome',
            'taglia',
            'data_inizio',
            'data_fine',
            'stato',
            'note',
            'creata_da',
            'creata_da_username',
            'creata_il',
        ]
        read_only_fields = [
            'id',
            'stato',
            'creata_da',
            'creata_da_username',
            'creata_il',
            'costume_codice',
            'costume_nome',
        ]


class PrenotazioneCreateSerializer(serializers.Serializer):
    costume = serializers.PrimaryKeyRelatedField(queryset=Inventario.objects.all())
    taglia = serializers.ChoiceField(choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE])
    data_inizio = serializers.DateField()
    data_fine = serializers.DateField()
    note = serializers.CharField(required=False, allow_blank=True, default='')

    def validate(self, attrs):
        if attrs['data_inizio'] > attrs['data_fine']:
            raise serializers.ValidationError({'data_fine': 'La data fine deve essere ≥ data inizio'})
        return attrs


class VoceListaSerializer(serializers.ModelSerializer):
    costume_codice = serializers.CharField(source='costume.codice', read_only=True)
    costume_nome = serializers.CharField(source='costume.nome', read_only=True)
    costume_has_immagine = serializers.SerializerMethodField()
    costume_tags = TagBriefSerializer(source='costume.tags', many=True, read_only=True)

    class Meta:
        model = VoceLista
        fields = [
            'id',
            'costume',
            'costume_codice',
            'costume_nome',
            'costume_has_immagine',
            'costume_tags',
            'taglia',
            'personaggio',
            'ordine',
        ]
        read_only_fields = [
            'id',
            'costume_codice',
            'costume_nome',
            'costume_has_immagine',
            'costume_tags',
        ]

    def get_costume_has_immagine(self, obj) -> bool:
        annotated = getattr(obj.costume, '_has_immagine', None)
        if annotated is not None:
            return bool(annotated)
        return obj.costume.foto.exists()


class VoceListaWriteSerializer(serializers.Serializer):
    costume = serializers.PrimaryKeyRelatedField(queryset=Inventario.objects.all())
    taglia = serializers.ChoiceField(
        choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE],
        required=False,
        allow_blank=True,
        default='',
    )
    personaggio = serializers.CharField(required=False, allow_blank=True, default='', max_length=160)
    ordine = serializers.IntegerField(required=False, min_value=0, default=0)


class ListaSerializer(serializers.ModelSerializer):
    creata_da_username = serializers.CharField(source='creata_da.username', read_only=True)
    voci = VoceListaSerializer(many=True, read_only=True)
    voci_count = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Lista
        fields = [
            'id',
            'nome',
            'note',
            'data_inizio',
            'data_fine',
            'creata_da',
            'creata_da_username',
            'creata_il',
            'aggiornata_il',
            'voci',
            'voci_count',
            'can_edit',
        ]
        read_only_fields = [
            'id',
            'creata_da',
            'creata_da_username',
            'creata_il',
            'aggiornata_il',
            'voci',
            'voci_count',
            'can_edit',
        ]

    def get_voci_count(self, obj) -> int:
        annotated = getattr(obj, '_voci_count', None)
        if annotated is not None:
            return int(annotated)
        return obj.voci.count()

    def get_can_edit(self, obj) -> bool:
        request = self.context.get('request')
        if request is None or not request.user.is_authenticated:
            return False
        return request.user.is_staff or obj.creata_da_id == request.user.id


class ListaWriteSerializer(serializers.Serializer):
    nome = serializers.CharField(max_length=160, required=False)
    note = serializers.CharField(required=False, allow_blank=True, default='')
    data_inizio = serializers.DateField(required=False, allow_null=True)
    data_fine = serializers.DateField(required=False, allow_null=True)
    voci = VoceListaWriteSerializer(many=True, required=False)

    def validate(self, attrs):
        if self.instance is None and not (attrs.get('nome') or '').strip():
            raise serializers.ValidationError({'nome': 'Il nome della lista è obbligatorio'})

        data_inizio = attrs.get('data_inizio', serializers.empty)
        data_fine = attrs.get('data_fine', serializers.empty)
        if self.instance is not None:
            if data_inizio is serializers.empty:
                data_inizio = self.instance.data_inizio
            if data_fine is serializers.empty:
                data_fine = self.instance.data_fine
        else:
            data_inizio = None if data_inizio is serializers.empty else data_inizio
            data_fine = None if data_fine is serializers.empty else data_fine

        if data_inizio and data_fine and data_inizio > data_fine:
            raise serializers.ValidationError({
                'data_fine': 'La data fine deve essere ≥ data inizio',
            })
        return attrs

    def validate_voci(self, value):
        if value is None:
            return []
        return value

    @staticmethod
    def _sync_voci(lista: Lista, voci_rows: list[dict]) -> None:
        lista.voci.all().delete()
        VoceLista.objects.bulk_create([
            VoceLista(
                lista=lista,
                costume=row['costume'],
                taglia=(row.get('taglia') or '').strip().upper(),
                personaggio=(row.get('personaggio') or '').strip(),
                ordine=row.get('ordine', index),
            )
            for index, row in enumerate(voci_rows)
        ])

    def create(self, validated_data):
        voci = validated_data.pop('voci', [])
        request = self.context['request']
        with transaction.atomic():
            lista = Lista.objects.create(
                nome=validated_data['nome'].strip(),
                note=(validated_data.get('note') or '').strip(),
                data_inizio=validated_data.get('data_inizio'),
                data_fine=validated_data.get('data_fine'),
                creata_da=request.user,
            )
            self._sync_voci(lista, voci)
        return lista

    def update(self, instance, validated_data):
        voci = validated_data.pop('voci', serializers.empty)
        with transaction.atomic():
            if 'nome' in validated_data:
                nome = validated_data['nome'].strip()
                if not nome:
                    raise serializers.ValidationError({'nome': 'Il nome della lista è obbligatorio'})
                instance.nome = nome
            if 'note' in validated_data:
                instance.note = (validated_data.get('note') or '').strip()
            if 'data_inizio' in validated_data:
                instance.data_inizio = validated_data.get('data_inizio')
            if 'data_fine' in validated_data:
                instance.data_fine = validated_data.get('data_fine')
            instance.save()
            if voci is not serializers.empty:
                self._sync_voci(instance, voci)
        return instance


class VoceListaAppendSerializer(serializers.Serializer):
    """Aggiunge una sola voce in coda (ordine = max+1)."""

    costume = serializers.PrimaryKeyRelatedField(queryset=Inventario.objects.all())
    taglia = serializers.ChoiceField(
        choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE],
        required=False,
        allow_blank=True,
        default='',
    )
    personaggio = serializers.CharField(required=False, allow_blank=True, default='', max_length=160)

    def create(self, validated_data):
        lista: Lista = self.context['lista']
        max_ordine = lista.voci.aggregate(m=Max('ordine'))['m']
        next_ordine = 0 if max_ordine is None else int(max_ordine) + 1
        return VoceLista.objects.create(
            lista=lista,
            costume=validated_data['costume'],
            taglia=(validated_data.get('taglia') or '').strip().upper(),
            personaggio=(validated_data.get('personaggio') or '').strip(),
            ordine=next_ordine,
        )


class CategoriaSerializer(serializers.ModelSerializer):
    count = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = Categoria
        fields = [
            'id',
            'slug',
            'nome',
            'ordine',
            'count',
            'can_delete',
            'creata_il',
            'aggiornata_il',
        ]
        read_only_fields = [
            'id',
            'slug',
            'ordine',
            'count',
            'can_delete',
            'creata_il',
            'aggiornata_il',
        ]

    def get_count(self, obj) -> int:
        annotated = getattr(obj, '_costumi_count', None)
        if annotated is not None:
            return int(annotated)
        return Inventario.objects.filter(categoria=obj.slug).count()

    def get_can_delete(self, obj) -> bool:
        # Solo gestori; eliminabile se inutilizzata (API rifiuta se ancora in uso).
        request = self.context.get('request')
        if not request or not user_can_manage_costumi(request.user):
            return False
        return self.get_count(obj) == 0


class CategoriaWriteSerializer(serializers.Serializer):
    nome = serializers.CharField(max_length=80)

    def validate_nome(self, value):
        nome = (value or '').strip()
        if not nome:
            raise serializers.ValidationError('Il nome della categoria è obbligatorio')
        return nome

    def _unique_slug(self, nome: str, exclude_pk=None) -> str:
        base = Categoria.slug_from_nome(nome)
        slug = base
        index = 2
        while True:
            qs = Categoria.objects.filter(slug=slug)
            if exclude_pk is not None:
                qs = qs.exclude(pk=exclude_pk)
            if not qs.exists():
                return slug
            suffix = f'_{index}'
            slug = f'{base[: max(1, 32 - len(suffix))]}{suffix}'
            index += 1

    def create(self, validated_data):
        nome = validated_data['nome']
        max_ordine = Categoria.objects.aggregate(m=Max('ordine'))['m']
        ordine = 0 if max_ordine is None else int(max_ordine) + 1
        return Categoria.objects.create(
            nome=nome,
            slug=self._unique_slug(nome),
            ordine=ordine,
        )

    def update(self, instance, validated_data):
        # Rename semplice: solo etichetta, slug invariato (costumi restano validi).
        instance.nome = validated_data['nome']
        instance.save(update_fields=['nome', 'aggiornata_il'])
        return instance


# ---------------------------------------------------------------------------
# Utenti / ruoli
# ---------------------------------------------------------------------------


class UtenteSerializer(serializers.ModelSerializer):
    ruolo = serializers.SerializerMethodField()
    ruolo_label = serializers.SerializerMethodField()
    is_privileged = serializers.SerializerMethodField()

    class Meta:
        model = UserModel
        fields = [
            'id',
            'username',
            'first_name',
            'last_name',
            'email',
            'is_active',
            'ruolo',
            'ruolo_label',
            'is_staff',
            'is_superuser',
            'is_privileged',
            'date_joined',
        ]
        read_only_fields = fields

    def get_ruolo(self, obj) -> str:
        return get_user_role(obj)

    def get_ruolo_label(self, obj) -> str:
        return get_user_role_label(obj)

    def get_is_privileged(self, obj) -> bool:
        """Staff/superuser cannot be edited via the in-app UI."""
        return bool(obj.is_staff or obj.is_superuser)


class UtenteWriteSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, required=False)
    first_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    last_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    email = serializers.EmailField(allow_blank=True, required=False)
    ruolo = serializers.ChoiceField(choices=ROLE_CHOICES, required=False)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)

    def validate_username(self, value):
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError('Username obbligatorio.')
        qs = UserModel.objects.filter(username__iexact=value)
        instance = self.instance
        if instance is not None:
            qs = qs.exclude(pk=instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Username già in uso.')
        return value

    def validate_password(self, value):
        if value in (None, ''):
            return value
        validate_password(value)
        return value

    def validate(self, attrs):
        creating = self.instance is None
        if creating and not attrs.get('username'):
            raise serializers.ValidationError({'username': 'Username obbligatorio.'})
        if creating and not attrs.get('ruolo'):
            raise serializers.ValidationError({'ruolo': 'Ruolo obbligatorio.'})
        return attrs

    def _assert_not_privileged(self, user):
        if user.is_staff or user.is_superuser:
            raise serializers.ValidationError(
                'Non è possibile creare o modificare utenti staff/superuser da questa pagina.'
            )

    def _assert_can_change_role_or_active(self, user, new_role=None, new_active=None):
        request = self.context.get('request')
        actor = getattr(request, 'user', None) if request else None

        current_role = get_user_role(user)
        role_after = new_role if new_role is not None else current_role
        active_after = user.is_active if new_active is None else new_active

        if actor and actor.pk == user.pk:
            if new_active is False:
                raise serializers.ValidationError(
                    'Non puoi disattivare il tuo stesso account.'
                )
            if (
                current_role == ROLE_AMMINISTRATORE
                and role_after != ROLE_AMMINISTRATORE
            ):
                raise serializers.ValidationError(
                    'Non puoi rimuovere il ruolo Amministratore da te stesso.'
                )

        # Losing an active Amministratore slot?
        was_active_admin = (
            user.is_active and current_role == ROLE_AMMINISTRATORE
        )
        will_be_active_admin = (
            active_after and role_after == ROLE_AMMINISTRATORE
        )
        if was_active_admin and not will_be_active_admin:
            if count_active_amministratori() <= 1:
                raise serializers.ValidationError(
                    'Deve restare almeno un Amministratore attivo.'
                )

    def create(self, validated_data):
        password = validated_data.pop('password', None) or ''
        ruolo = validated_data.pop('ruolo')
        is_active = validated_data.pop('is_active', True)

        if not password:
            password = generate_readable_password()
        else:
            validate_password(password)

        user = UserModel(
            username=validated_data['username'],
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', ''),
            email=validated_data.get('email', ''),
            is_active=is_active,
            is_staff=False,
            is_superuser=False,
        )
        user.set_password(password)
        user.save()
        set_user_role(user, ruolo)
        # Return the initial password once so the admin can copy it.
        user._initial_password = password
        return user

    def update(self, instance, validated_data):
        self._assert_not_privileged(instance)

        new_role = validated_data.get('ruolo')
        new_active = validated_data.get('is_active')
        self._assert_can_change_role_or_active(
            instance,
            new_role=new_role,
            new_active=new_active,
        )

        if 'username' in validated_data:
            instance.username = validated_data['username']
        if 'first_name' in validated_data:
            instance.first_name = validated_data['first_name']
        if 'last_name' in validated_data:
            instance.last_name = validated_data['last_name']
        if 'email' in validated_data:
            instance.email = validated_data['email']
        if 'is_active' in validated_data:
            instance.is_active = validated_data['is_active']

        # Never allow elevating to staff via this API.
        instance.is_staff = False
        instance.is_superuser = False
        instance.save()

        if new_role is not None:
            set_user_role(instance, new_role)

        return instance


class CambiaPasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError('Password attuale non corretta.')
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context['request'].user)
        return value

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


class ReimpostaPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    def validate_password(self, value):
        if value in (None, ''):
            return value
        validate_password(value)
        return value

    def save(self, **kwargs):
        user = self.context['user']
        password = self.validated_data.get('password') or ''
        if not password:
            password = generate_readable_password()
        else:
            validate_password(password)
        user.set_password(password)
        user.save(update_fields=['password'])
        user._initial_password = password
        return user
