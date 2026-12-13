from django.db import transaction
from django.db.models import Max
from rest_framework import serializers

from .models import Categoria, FotoCostume, Inventario, InventarioTaglia, Lista, Prenotazione, VoceLista
from .permissions import user_can_manage_costumi


class TagliaStockSerializer(serializers.Serializer):
    taglia = serializers.ChoiceField(choices=[(t, t) for t in Inventario.TAGLIE_AMMESSE])
    quantita = serializers.IntegerField(min_value=1)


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


class CostumeSerializer(serializers.ModelSerializer):
    has_immagine = serializers.SerializerMethodField()
    foto = FotoCostumeSerializer(many=True, read_only=True)
    taglie_stock = TagliaStockSerializer(source='stock_taglie', many=True, read_only=True)

    class Meta:
        model = Inventario
        fields = [
            'id',
            'codice',
            'nome',
            'descrizione',
            'categoria',
            'has_immagine',
            'foto',
            'taglie_stock',
        ]
        read_only_fields = ['id', 'codice', 'has_immagine', 'foto', 'taglie_stock']

    def get_has_immagine(self, obj) -> bool:
        annotated = getattr(obj, '_has_immagine', None)
        if annotated is not None:
            return bool(annotated)
        return obj.foto.exists()


class CostumeWriteSerializer(serializers.ModelSerializer):
    taglie_stock = TagliaStockSerializer(many=True, required=False)

    class Meta:
        model = Inventario
        fields = [
            'nome',
            'descrizione',
            'categoria',
            'taglie_stock',
        ]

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

    def create(self, validated_data):
        stock = validated_data.pop('taglie_stock', [])
        with transaction.atomic():
            item = Inventario.objects.create(**validated_data)
            self._sync_stock(item, stock)
        return item

    def update(self, instance, validated_data):
        stock = validated_data.pop('taglie_stock', serializers.empty)
        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            if stock is not serializers.empty:
                self._sync_stock(instance, stock)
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

    class Meta:
        model = VoceLista
        fields = [
            'id',
            'costume',
            'costume_codice',
            'costume_nome',
            'costume_has_immagine',
            'taglia',
            'personaggio',
            'ordine',
        ]
        read_only_fields = [
            'id',
            'costume_codice',
            'costume_nome',
            'costume_has_immagine',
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
