import os
from datetime import datetime, timezone

from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .fotos import delete_foto, next_foto_ordine, set_foto_principale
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
from .pagination import CostumePagination
from .passwords import generate_readable_password
from .permissions import (
    ROLE_CHOICES,
    ROLE_LABELS,
    CanManageCostumi,
    CanManageUsers,
    IsAuthenticatedOrReadOnlyAuthenticated,
    get_user_role,
    user_can_manage_costumi,
    user_can_manage_users,
)
from .prenotazioni import (
    assert_can_prenotare,
    disponibilita_costume,
    exists_taglia_libera_nel_periodo,
    overlapping_attive_qs,
)
from .serializers import (
    CambiaPasswordSerializer,
    CategoriaSerializer,
    CategoriaWriteSerializer,
    CostumeSerializer,
    CostumeWriteSerializer,
    FotoCostumeSerializer,
    ListaSerializer,
    ListaWriteSerializer,
    PrenotazioneCreateSerializer,
    PrenotazioneSerializer,
    ReimpostaPasswordSerializer,
    TagSerializer,
    TagWriteSerializer,
    UtenteSerializer,
    UtenteWriteSerializer,
    VoceListaAppendSerializer,
)

User = get_user_model()

# Timestamp of process start (module import); used by /api/health/
PROCESS_STARTED_AT = datetime.now(timezone.utc).isoformat()


def generate_next_codice() -> str:
    last_item = Inventario.objects.order_by('-codice').first()
    if last_item:
        return f'{int(last_item.codice) + 1:05d}'
    return '00001'


def costumi_base_queryset():
    """Lista/detail senza caricare i blob; annota has_immagine e stock totale."""
    return (
        Inventario.objects
        .prefetch_related(
            Prefetch(
                'stock_taglie',
                queryset=InventarioTaglia.objects.order_by('taglia'),
            ),
            Prefetch(
                'foto',
                queryset=FotoCostume.objects.defer('immagine').order_by('ordine', 'id'),
            ),
            Prefetch(
                'tags',
                queryset=Tag.objects.order_by('nome'),
            ),
            Prefetch(
                'movimenti_prestito',
                queryset=MovimentoPrestito.objects.select_related('registrato_da').order_by(
                    '-registrato_il', '-id',
                ),
            ),
        )
        .annotate(
            _has_immagine=Exists(
                FotoCostume.objects.filter(costume_id=OuterRef('pk')),
            ),
            _stock_totale=Coalesce(Sum('stock_taglie__quantita'), Value(0)),
        )
        .order_by('codice')
    )


def filter_costumi_queryset(queryset, query_params):
    q = (query_params.get('q') or '').strip()
    if q:
        queryset = queryset.filter(
            Q(nome__icontains=q)
            | Q(descrizione__icontains=q)
            | Q(tags__nome__icontains=q)
            | Q(codice_armadio__iexact=q)
            | Q(luogo_custodia__icontains=q)
        ).distinct()

    categoria = (query_params.get('categoria') or '').strip()
    if categoria:
        queryset = queryset.filter(categoria=categoria)

    prestito = (query_params.get('prestito') or '').strip()
    if prestito:
        if prestito not in Inventario.StatoPrestito.values:
            return queryset.none()
        queryset = queryset.filter(stato_prestito=prestito)

    tag_param = (query_params.get('tag') or '').strip()
    if tag_param:
        if tag_param.isdigit():
            queryset = queryset.filter(tags__id=int(tag_param)).distinct()
        else:
            queryset = queryset.filter(tags__nome__iexact=tag_param).distinct()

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
    Riceve {"username": "...", "password": "..."} → access token (10 min) e refresh (30 giorni).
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
            'refresh': str(refresh),
        })


class MeView(APIView):
    """
    GET /api/me/
    Profilo corrente + ruolo e flag di gestione per il frontend.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        ruolo = get_user_role(user)
        return Response({
            'id': user.id,
            'username': user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'is_staff': bool(user.is_staff),
            'is_superuser': bool(user.is_superuser),
            'ruolo': ruolo,
            'ruolo_label': ROLE_LABELS[ruolo],
            'can_manage_costumi': user_can_manage_costumi(user),
            'can_manage_users': user_can_manage_users(user),
        })


class CambiaPasswordView(APIView):
    """
    POST /api/me/cambia-password/
    Cambia la propria password (tutti gli utenti autenticati).
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = CambiaPasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Password aggiornata.'})


class GeneraPasswordView(APIView):
    """
    POST /api/utenti/genera-password/
    Genera una password leggibile da copiare (solo gestori utenti).
    """
    permission_classes = [permissions.IsAuthenticated, CanManageUsers]

    def post(self, request):
        return Response({'password': generate_readable_password()})


class UtentiListCreateView(APIView):
    """
    GET  /api/utenti/
    POST /api/utenti/
    """
    permission_classes = [permissions.IsAuthenticated, CanManageUsers]

    def get(self, request):
        users = User.objects.all().prefetch_related('groups').order_by(
            'last_name', 'first_name', 'username',
        )
        return Response(UtenteSerializer(users, many=True).data)

    def post(self, request):
        serializer = UtenteWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        payload = UtenteSerializer(user).data
        payload['password'] = getattr(user, '_initial_password', None)
        return Response(payload, status=status.HTTP_201_CREATED)


class UtentiDetailView(APIView):
    """
    GET   /api/utenti/<id>/
    PATCH /api/utenti/<id>/
    """
    permission_classes = [permissions.IsAuthenticated, CanManageUsers]

    def get_object(self, pk):
        return get_object_or_404(User.objects.prefetch_related('groups'), pk=pk)

    def get(self, request, pk):
        return Response(UtenteSerializer(self.get_object(pk)).data)

    def patch(self, request, pk):
        user = self.get_object(pk)
        if user.is_staff or user.is_superuser:
            return Response(
                {'detail': 'Non è possibile modificare utenti staff/superuser da questa pagina.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = UtenteWriteSerializer(
            user,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UtenteSerializer(user).data)


class UtentiReimpostaPasswordView(APIView):
    """
    POST /api/utenti/<id>/reimposta-password/
    Body opzionale: {"password": "..."} — se assente, ne genera una leggibile.
    """
    permission_classes = [permissions.IsAuthenticated, CanManageUsers]

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        if user.is_staff or user.is_superuser:
            return Response(
                {'detail': 'Non è possibile reimpostare la password di utenti staff/superuser.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ReimpostaPasswordSerializer(
            data=request.data,
            context={'request': request, 'user': user},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response({
            'detail': 'Password reimpostata.',
            'password': getattr(user, '_initial_password', None),
            'user': UtenteSerializer(user).data,
        })


class RuoliMetaView(APIView):
    """
    GET /api/utenti/ruoli/
    Legenda ruoli per la pagina Utenti.
    """
    permission_classes = [permissions.IsAuthenticated, CanManageUsers]

    def get(self, request):
        descriptions = {
            'amministratore': (
                'Tutto ciò che può fare un Gestore costumi, più la gestione utenti.'
            ),
            'gestore_costumi': (
                'Gestisce costumi, foto, stock, categorie, tag, prestiti, '
                'prenotazioni e liste.'
            ),
            'collaboratore': (
                'Consulta catalogo, categorie, tag e prenotazioni; gestisce solo '
                'le proprie liste.'
            ),
        }
        return Response([
            {
                'ruolo': code,
                'label': label,
                'descrizione': descriptions[code],
            }
            for code, label in ROLE_CHOICES
        ])


class CostumiListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/costumi/?q=&categoria=&taglia=&prestito=&tag=&dal=&al=&page=&page_size=
    POST /api/costumi/
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]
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

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx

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
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return costumi_base_queryset()

    def get_serializer_class(self):
        if self.request.method == 'PATCH':
            return CostumeWriteSerializer
        return CostumeSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx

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
    Facet leggeri per filtri, badge e suggerimenti del luogo di custodia.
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

        prestito_counts = {
            row['stato_prestito']: row['count']
            for row in qs.values('stato_prestito').annotate(count=Count('id'))
        }
        prestito = [
            {
                'stato': choice.value,
                'label': choice.label,
                'count': prestito_counts.get(choice.value, 0),
            }
            for choice in Inventario.StatoPrestito
        ]

        tags = [
            {
                'id': tag.id,
                'nome': tag.nome,
                'count': tag._costumi_count,
            }
            for tag in Tag.objects.annotate(_costumi_count=Count('costumi')).order_by('nome')
        ]

        return Response({
            'totale': totale,
            'categorie': categorie,
            'prestito': prestito,
            'tags': tags,
            'luoghi_custodia': Inventario.luoghi_custodia_suggerimenti(),
        })


def _prepare_uploaded_image(request):
    uploaded = request.FILES.get('file')
    if uploaded is None:
        return None, Response(
            {'detail': 'Campo file obbligatorio (multipart)'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    content_type = (uploaded.content_type or '').lower()
    try:
        data, content_type = prepare_costume_image(uploaded.read(), content_type)
    except ImagePrepareError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return (data, content_type), None


class CostumeImageView(APIView):
    """
    GET/PUT/DELETE /api/costumi/<id>/immagine/
    Compatibilità thumbnail: serve/aggiorna/elimina la foto principale (ordine=0).
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, pk):
        get_object_or_404(Inventario, pk=pk)
        foto = (
            FotoCostume.objects.filter(costume_id=pk)
            .order_by('ordine', 'id')
            .only('immagine', 'immagine_content_type')
            .first()
        )
        if foto is None:
            return Response({'detail': 'Immagine non presente'}, status=status.HTTP_404_NOT_FOUND)

        content_type = foto.immagine_content_type or 'application/octet-stream'
        return HttpResponse(bytes(foto.immagine), content_type=content_type)

    def put(self, request, pk):
        item = get_object_or_404(Inventario, pk=pk)
        prepared, error = _prepare_uploaded_image(request)
        if error is not None:
            return error
        data, content_type = prepared

        with transaction.atomic():
            principale = (
                FotoCostume.objects.select_for_update()
                .filter(costume=item)
                .order_by('ordine', 'id')
                .first()
            )
            if principale is None:
                FotoCostume.objects.create(
                    costume=item,
                    immagine=data,
                    immagine_content_type=content_type,
                    ordine=0,
                )
            else:
                principale.immagine = data
                principale.immagine_content_type = content_type
                principale.save(update_fields=['immagine', 'immagine_content_type'])
                if principale.ordine != 0:
                    set_foto_principale(principale)

        return Response(
            CostumeSerializer(costumi_base_queryset().get(pk=item.pk)).data,
            status=status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        item = get_object_or_404(Inventario, pk=pk)
        principale = item.foto.order_by('ordine', 'id').first()
        if principale is not None:
            delete_foto(principale)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CostumeFotoListCreateView(APIView):
    """
    GET  /api/costumi/<id>/foto/  — metadata foto (senza blob)
    POST /api/costumi/<id>/foto/  — aggiunge una foto (multipart file)
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, pk):
        costume = get_object_or_404(Inventario, pk=pk)
        qs = costume.foto.defer('immagine').order_by('ordine', 'id')
        return Response(FotoCostumeSerializer(qs, many=True).data)

    def post(self, request, pk):
        costume = get_object_or_404(Inventario, pk=pk)
        prepared, error = _prepare_uploaded_image(request)
        if error is not None:
            return error
        data, content_type = prepared

        with transaction.atomic():
            foto = FotoCostume.objects.create(
                costume=costume,
                immagine=data,
                immagine_content_type=content_type,
                ordine=next_foto_ordine(costume),
            )

        return Response(
            FotoCostumeSerializer(foto).data,
            status=status.HTTP_201_CREATED,
        )


class CostumeFotoDetailView(APIView):
    """
    GET/DELETE /api/costumi/<costume_id>/foto/<foto_id>/
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]

    def get_foto(self, costume_id, foto_id) -> FotoCostume:
        return get_object_or_404(FotoCostume, pk=foto_id, costume_id=costume_id)

    def get(self, request, pk, foto_id):
        foto = self.get_foto(pk, foto_id)
        content_type = foto.immagine_content_type or 'application/octet-stream'
        return HttpResponse(bytes(foto.immagine), content_type=content_type)

    def delete(self, request, pk, foto_id):
        foto = self.get_foto(pk, foto_id)
        delete_foto(foto)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CostumeFotoPrincipaleView(APIView):
    """POST /api/costumi/<id>/foto/<foto_id>/principale/ — imposta foto principale."""
    permission_classes = [CanManageCostumi]

    def post(self, request, pk, foto_id):
        foto = get_object_or_404(FotoCostume, pk=foto_id, costume_id=pk)
        set_foto_principale(foto)
        costume = costumi_base_queryset().get(pk=pk)
        return Response(CostumeSerializer(costume).data)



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
    permission_classes = [CanManageCostumi]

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
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]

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
    permission_classes = [CanManageCostumi]

    def post(self, request, pk):
        prenotazione = get_object_or_404(Prenotazione, pk=pk)
        if prenotazione.stato != Prenotazione.Stato.ANNULLATA:
            prenotazione.stato = Prenotazione.Stato.ANNULLATA
            prenotazione.save(update_fields=['stato'])
        prenotazione = Prenotazione.objects.select_related('costume', 'creata_da').get(pk=pk)
        return Response(PrenotazioneSerializer(prenotazione).data)


def liste_base_queryset():
    costume_qs = (
        Inventario.objects.annotate(
            _has_immagine=Exists(
                FotoCostume.objects.filter(costume_id=OuterRef('pk')),
            ),
        )
        .prefetch_related(
            Prefetch('tags', queryset=Tag.objects.order_by('nome')),
        )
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


def tags_with_counts():
    return list(Tag.objects.annotate(_costumi_count=Count('costumi')).order_by('nome'))


class TagListCreateView(APIView):
    """
    GET  /api/tags/?q=
    POST /api/tags/  (gestori)
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]

    def get(self, request):
        qs = tags_with_counts()
        q = (request.query_params.get('q') or '').strip()
        if q:
            qs = [t for t in qs if q.casefold() in t.nome.casefold()]
        return Response(
            TagSerializer(qs, many=True, context={'request': request}).data
        )

    def post(self, request):
        serializer = TagWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tag = serializer.save()
        tag._costumi_count = 0
        return Response(
            TagSerializer(tag, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class TagDetailView(APIView):
    """
    GET/PATCH/DELETE /api/tags/<id>/
    PATCH/DELETE: solo gestori.
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]

    def get_object(self, pk: int) -> Tag:
        return get_object_or_404(Tag, pk=pk)

    def get(self, request, pk):
        tag = self.get_object(pk)
        tag._costumi_count = tag.costumi.count()
        return Response(TagSerializer(tag, context={'request': request}).data)

    def patch(self, request, pk):
        tag = self.get_object(pk)
        serializer = TagWriteSerializer(tag, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if 'nome' not in serializer.validated_data:
            return Response(
                {'nome': 'Specifica il nuovo nome del tag.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        tag = serializer.save()
        tag._costumi_count = tag.costumi.count()
        return Response(TagSerializer(tag, context={'request': request}).data)

    def delete(self, request, pk):
        tag = self.get_object(pk)
        tag.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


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
    POST /api/categorie/  (gestori costumi)
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]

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
    PATCH/DELETE: solo gestori. DELETE bloccata se ancora in uso.
    """
    permission_classes = [IsAuthenticatedOrReadOnlyAuthenticated]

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
