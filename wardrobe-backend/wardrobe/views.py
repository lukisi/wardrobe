import os
from datetime import datetime, timezone

from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import BooleanField, Case, Count, Exists, OuterRef, Prefetch, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .immagine import ImagePrepareError, prepare_costume_image
from .models import Categoria, Inventario, InventarioTaglia, Lista, Prenotazione, VoceLista
from .pagination import CostumePagination
from .prenotazioni import (
    assert_can_prenotare,
    disponibilita_costume,
    exists_taglia_libera_nel_periodo,
    overlapping_attive_qs,
)
from .serializers import (
    CategoriaSerializer,
    CategoriaWriteSerializer,
    CostumeSerializer,
    CostumeWriteSerializer,
    ListaSerializer,
    ListaWriteSerializer,
    PrenotazioneCreateSerializer,
    PrenotazioneSerializer,
    VoceListaAppendSerializer,
)

# Timestamp of process start (module import); used by /api/health/
PROCESS_STARTED_AT = datetime.now(timezone.utc).isoformat()


def generate_next_codice() -> str:
    last_item = Inventario.objects.order_by('-codice').first()
    if last_item:
        return f'{int(last_item.codice) + 1:05d}'
    return '00001'


def costumi_base_queryset():
    """Lista/detail senza caricare il blob; annota immagine e stock totale."""
    return (
        Inventario.objects.defer('immagine')
        .prefetch_related(
            Prefetch(
                'stock_taglie',
                queryset=InventarioTaglia.objects.order_by('taglia'),
            )
        )
        .annotate(
            _has_immagine=Case(
                When(immagine__isnull=True, then=Value(False)),
                default=Value(True),
                output_field=BooleanField(),
            ),
            _stock_totale=Coalesce(Sum('stock_taglie__quantita'), Value(0)),
        )
        .order_by('codice')
    )


def filter_costumi_queryset(queryset, query_params):
    q = (query_params.get('q') or '').strip()
    if q:
        queryset = queryset.filter(
            Q(nome__icontains=q) | Q(descrizione__icontains=q)
        )

    categoria = (query_params.get('categoria') or '').strip()
    if categoria:
        queryset = queryset.filter(categoria=categoria)

    taglia = (query_params.get('taglia') or '').strip().upper()
    dal = (query_params.get('dal') or '').strip()
    al = (query_params.get('al') or '').strip()

    if dal and al:
        try:
            from datetime import date as date_cls
            data_inizio = date_cls.fromisoformat(dal)
            data_fine = date_cls.fromisoformat(al)
        except ValueError:
            return queryset.none()
        if data_inizio > data_fine:
            return queryset.none()
        queryset = queryset.filter(
            exists_taglia_libera_nel_periodo(
                data_inizio,
                data_fine,
                taglia=taglia or None,
            )
        )
    elif taglia:
        # Exists evita JOIN multipli che altererebbero _stock_totale
        queryset = queryset.filter(
            Exists(
                InventarioTaglia.objects.filter(
                    costume_id=OuterRef('pk'),
                    taglia=taglia,
                    quantita__gt=0,
                )
            )
        )

    return queryset


class HealthView(APIView):
    """
    GET /api/health/
    Public liveness probe: no auth, no database access.
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        payload = {
            'status': 'ok',
            'deployed_at': PROCESS_STARTED_AT,
        }
        commit = os.environ.get('RENDER_GIT_COMMIT')
        if commit:
            payload['commit'] = commit
        return Response(payload)


class LoginView(APIView):
    """
    POST /api/login/
    Riceve {"username": "...", "password": "..."} → restituisce access token (10 min)
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')

        if not username or not password:
            return Response(
                {'detail': 'username e password obbligatori'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = authenticate(username=username, password=password)
        if user is None:
            return Response(
                {'detail': 'Credenziali non valide'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        refresh = RefreshToken.for_user(user)
        return Response({
            'access': str(refresh.access_token),
        })


class CostumiListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/costumi/?q=&categoria=&taglia=&dal=&al=&page=&page_size=
    POST /api/costumi/
    """
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = CostumePagination

    def get_queryset(self):
        return filter_costumi_queryset(
            costumi_base_queryset(),
            self.request.query_params,
        )

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CostumeWriteSerializer
        return CostumeSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            item = serializer.save(codice=generate_next_codice())

        return Response(
            CostumeSerializer(costumi_base_queryset().get(pk=item.pk)).data,
            status=status.HTTP_201_CREATED,
        )


class CostumiDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET/PATCH/DELETE /api/costumi/<id>/
    """
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return costumi_base_queryset()

    def get_serializer_class(self):
        if self.request.method == 'PATCH':
            return CostumeWriteSerializer
        return CostumeSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        instance = costumi_base_queryset().get(pk=instance.pk)
        return Response(CostumeSerializer(instance).data)


class CostumiMetaView(APIView):
    """
    GET /api/costumi/meta/
    Facet leggeri per filtri e badge.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = Inventario.objects.all()
        totale = qs.count()

        counts = {
            row['categoria']: row['count']
            for row in qs.values('categoria').annotate(count=Count('id'))
        }

        categorie = [
            {
                'categoria': cat.slug,
                'label': cat.nome,
                'count': counts.get(cat.slug, 0),
            }
            for cat in Categoria.objects.all()
        ]

        # Include eventuali slug orfani ancora presenti sui costumi.
        known = {row['categoria'] for row in categorie}
        for slug, count in sorted(counts.items()):
            if slug not in known:
                categorie.append({
                    'categoria': slug,
                    'label': slug,
                    'count': count,
                })

        return Response({
            'totale': totale,
            'categorie': categorie,
        })


class CostumeImageView(APIView):
    """
    GET/PUT/DELETE /api/costumi/<id>/immagine/
    """
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, pk):
        item = get_object_or_404(
            Inventario.objects.only('id', 'immagine', 'immagine_content_type'),
            pk=pk,
        )
        if item.immagine is None:
            return Response({'detail': 'Immagine non presente'}, status=status.HTTP_404_NOT_FOUND)

        content_type = item.immagine_content_type or 'application/octet-stream'
        return HttpResponse(bytes(item.immagine), content_type=content_type)

    def put(self, request, pk):
        item = get_object_or_404(Inventario, pk=pk)
        uploaded = request.FILES.get('file')
        if uploaded is None:
            return Response(
                {'detail': 'Campo file obbligatorio (multipart)'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        content_type = (uploaded.content_type or '').lower()
        try:
            data, content_type = prepare_costume_image(uploaded.read(), content_type)
        except ImagePrepareError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        item.immagine = data
        item.immagine_content_type = content_type
        item.save(update_fields=['immagine', 'immagine_content_type'])

        return Response(
            CostumeSerializer(costumi_base_queryset().get(pk=item.pk)).data,
            status=status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        item = get_object_or_404(Inventario, pk=pk)
        item.immagine = None
        item.immagine_content_type = ''
        item.save(update_fields=['immagine', 'immagine_content_type'])
        return Response(status=status.HTTP_204_NO_CONTENT)


# Alias Fase 1 (deprecati)
class InventarioListView(APIView):
    """GET /api/inventario/ → lista non paginata (alias legacy)."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        items = costumi_base_queryset()
        return Response(CostumeSerializer(items, many=True).data)


class InventarioCreateView(generics.CreateAPIView):
    """POST /api/inventario/create/ → alias legacy di POST /api/costumi/."""
    queryset = Inventario.objects.all()
    serializer_class = CostumeWriteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            item = serializer.save(codice=generate_next_codice())

        return Response(
            CostumeSerializer(costumi_base_queryset().get(pk=item.pk)).data,
            status=status.HTTP_201_CREATED,
        )


class CostumeDisponibilitaView(APIView):
    """
    GET /api/costumi/<id>/disponibilita/?dal=YYYY-MM-DD&al=YYYY-MM-DD
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        costume = get_object_or_404(Inventario.objects.prefetch_related('stock_taglie'), pk=pk)
        dal = request.query_params.get('dal')
        al = request.query_params.get('al')
        if not dal or not al:
            return Response(
                {'detail': 'Parametri dal e al obbligatori (YYYY-MM-DD)'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            from datetime import date as date_cls
            data_inizio = date_cls.fromisoformat(dal)
            data_fine = date_cls.fromisoformat(al)
        except ValueError:
            return Response(
                {'detail': 'Date non valide. Usa YYYY-MM-DD'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if data_inizio > data_fine:
            return Response(
                {'detail': 'dal deve essere ≤ al'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({
            'costume': costume.id,
            'dal': data_inizio,
            'al': data_fine,
            'taglie': disponibilita_costume(costume, data_inizio, data_fine),
        })


class PrenotazioniListCreateView(APIView):
    """
    GET  /api/prenotazioni/?dal=&al=&costume=&stato=&taglia=
    POST /api/prenotazioni/
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = Prenotazione.objects.select_related('costume', 'creata_da').all()

        costume = request.query_params.get('costume')
        if costume:
            qs = qs.filter(costume_id=costume)

        stato = (request.query_params.get('stato') or '').strip()
        if stato:
            qs = qs.filter(stato=stato)

        taglia = (request.query_params.get('taglia') or '').strip().upper()
        if taglia:
            qs = qs.filter(taglia=taglia)

        dal = request.query_params.get('dal')
        al = request.query_params.get('al')
        if dal and al:
            try:
                from datetime import date as date_cls
                data_inizio = date_cls.fromisoformat(dal)
                data_fine = date_cls.fromisoformat(al)
                qs = qs.filter(data_inizio__lte=data_fine, data_fine__gte=data_inizio)
            except ValueError:
                return Response(
                    {'detail': 'Date non valide. Usa YYYY-MM-DD'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return Response(PrenotazioneSerializer(qs, many=True).data)

    def post(self, request):
        serializer = PrenotazioneCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        costume = data['costume']
        taglia = data['taglia']
        data_inizio = data['data_inizio']
        data_fine = data['data_fine']

        try:
            with transaction.atomic():
                InventarioTaglia.objects.select_for_update().filter(
                    costume_id=costume.id,
                    taglia=taglia,
                ).first()
                list(
                    overlapping_attive_qs(
                        costume.id, taglia, data_inizio, data_fine,
                    ).select_for_update()
                )
                assert_can_prenotare(costume.id, taglia, data_inizio, data_fine)
                prenotazione = Prenotazione.objects.create(
                    costume=costume,
                    taglia=taglia,
                    data_inizio=data_inizio,
                    data_fine=data_fine,
                    note=data.get('note') or '',
                    creata_da=request.user,
                    stato=Prenotazione.Stato.ATTIVA,
                )
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, 'message_dict') else {'detail': list(exc.messages)}
            return Response(detail, status=status.HTTP_400_BAD_REQUEST)

        prenotazione = Prenotazione.objects.select_related('costume', 'creata_da').get(pk=prenotazione.pk)
        return Response(
            PrenotazioneSerializer(prenotazione).data,
            status=status.HTTP_201_CREATED,
        )


class PrenotazioneDetailView(APIView):
    """GET /api/prenotazioni/<id>/"""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        prenotazione = get_object_or_404(
            Prenotazione.objects.select_related('costume', 'creata_da'),
            pk=pk,
        )
        return Response(PrenotazioneSerializer(prenotazione).data)


class PrenotazioneAnnullaView(APIView):
    """POST /api/prenotazioni/<id>/annulla/"""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        prenotazione = get_object_or_404(Prenotazione, pk=pk)
        if prenotazione.stato != Prenotazione.Stato.ANNULLATA:
            prenotazione.stato = Prenotazione.Stato.ANNULLATA
            prenotazione.save(update_fields=['stato'])
        prenotazione = Prenotazione.objects.select_related('costume', 'creata_da').get(pk=pk)
        return Response(PrenotazioneSerializer(prenotazione).data)


def liste_base_queryset():
    costume_qs = Inventario.objects.defer('immagine').annotate(
        _has_immagine=Case(
            When(immagine__isnull=True, then=Value(False)),
            default=Value(True),
            output_field=BooleanField(),
        ),
    )
    voci_qs = VoceLista.objects.order_by('ordine', 'id').prefetch_related(
        Prefetch('costume', queryset=costume_qs),
    )
    return (
        Lista.objects.select_related('creata_da')
        .prefetch_related(Prefetch('voci', queryset=voci_qs))
        .annotate(_voci_count=Count('voci'))
        .order_by('-aggiornata_il', '-id')
    )


def user_can_edit_lista(user, lista: Lista) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or lista.creata_da_id == user.id))


class ListeListCreateView(APIView):
    """
    GET  /api/liste/
    POST /api/liste/
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = liste_base_queryset()
        return Response(ListaSerializer(qs, many=True, context={'request': request}).data)

    def post(self, request):
        serializer = ListaWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        lista = serializer.save()
        lista = liste_base_queryset().get(pk=lista.pk)
        return Response(
            ListaSerializer(lista, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class ListaDetailView(APIView):
    """
    GET/PATCH/DELETE /api/liste/<id>/
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        lista = get_object_or_404(liste_base_queryset(), pk=pk)
        return Response(ListaSerializer(lista, context={'request': request}).data)

    def patch(self, request, pk):
        lista = get_object_or_404(liste_base_queryset(), pk=pk)
        if not user_can_edit_lista(request.user, lista):
            return Response(
                {'detail': 'Solo il creatore o lo staff possono modificare questa lista.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ListaWriteSerializer(
            lista,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        lista = serializer.save()
        lista = liste_base_queryset().get(pk=lista.pk)
        return Response(ListaSerializer(lista, context={'request': request}).data)

    def delete(self, request, pk):
        lista = get_object_or_404(Lista, pk=pk)
        if not user_can_edit_lista(request.user, lista):
            return Response(
                {'detail': 'Solo il creatore o lo staff possono eliminare questa lista.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        lista.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListaVoceAppendView(APIView):
    """
    POST /api/liste/<id>/voci/
    Aggiunge una voce in coda (ordine = max+1). Solo creatore o staff.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        lista = get_object_or_404(liste_base_queryset(), pk=pk)
        if not user_can_edit_lista(request.user, lista):
            return Response(
                {'detail': 'Solo il creatore o lo staff possono modificare questa lista.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = VoceListaAppendSerializer(
            data=request.data,
            context={'request': request, 'lista': lista},
        )
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            serializer.save()
        lista = liste_base_queryset().get(pk=lista.pk)
        return Response(
            ListaSerializer(lista, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


def categorie_with_counts():
    """Annota ogni categoria con il numero di costumi che usano lo slug."""
    counts = {
        row['categoria']: row['count']
        for row in Inventario.objects.values('categoria').annotate(count=Count('id'))
    }
    categories = list(Categoria.objects.all())
    for cat in categories:
        cat._costumi_count = counts.get(cat.slug, 0)
    return categories


class CategorieListCreateView(APIView):
    """
    GET  /api/categorie/
    POST /api/categorie/  (authenticated)
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        rows = categorie_with_counts()
        return Response(
            CategoriaSerializer(rows, many=True, context={'request': request}).data
        )

    def post(self, request):
        serializer = CategoriaWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        categoria = serializer.save()
        categoria._costumi_count = 0
        return Response(
            CategoriaSerializer(categoria, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class CategoriaDetailView(APIView):
    """
    GET/PATCH/DELETE /api/categorie/<slug>/
    PATCH: rinomina (solo nome). DELETE: staff oppure categoria inutilizzata.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self, slug: str) -> Categoria:
        return get_object_or_404(Categoria, slug=slug)

    def get(self, request, slug):
        categoria = self.get_object(slug)
        categoria._costumi_count = Inventario.objects.filter(categoria=categoria.slug).count()
        return Response(CategoriaSerializer(categoria, context={'request': request}).data)

    def patch(self, request, slug):
        categoria = self.get_object(slug)
        serializer = CategoriaWriteSerializer(categoria, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if 'nome' not in serializer.validated_data:
            return Response(
                {'nome': 'Specifica il nuovo nome della categoria.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        categoria = serializer.save()
        categoria._costumi_count = Inventario.objects.filter(categoria=categoria.slug).count()
        return Response(CategoriaSerializer(categoria, context={'request': request}).data)

    def delete(self, request, slug):
        categoria = self.get_object(slug)
        count = Inventario.objects.filter(categoria=categoria.slug).count()
        if count > 0 and not request.user.is_staff:
            return Response(
                {
                    'detail': (
                        'Solo lo staff può eliminare una categoria in uso '
                        f'({count} costumi).'
                    ),
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        if count > 0:
            return Response(
                {
                    'detail': (
                        'Impossibile eliminare: ci sono ancora costumi in questa categoria. '
                        'Spostali prima in un’altra categoria.'
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        categoria.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
