import os
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from .immagine import (
    IMMAGINE_MAX_EDGE,
    ImagePrepareError,
    prepare_costume_image,
)
from .models import Categoria, FotoCostume, Inventario, Lista, MovimentoPrestito, Tag, VoceLista
from .passwords import generate_readable_password
from .permissions import (
    AMMINISTRATORI_GROUP,
    COLLABORATORI_GROUP,
    GESTISCE_COSTUMI_CODENAME,
    GESTISCE_UTENTI_CODENAME,
    GESTORI_COSTUMI_GROUP,
    ROLE_AMMINISTRATORE,
    ROLE_COLLABORATORE,
    ROLE_GESTORE_COSTUMI,
    get_user_role,
    set_user_role,
)


def _png_bytes(width: int, height: int, color=(10, 20, 30)) -> bytes:
    img = Image.new('RGB', (width, height), color)
    buf = BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def _ensure_role_groups():
    """Ensure role groups + permissions exist (as migration 0013 would)."""
    from django.contrib.contenttypes.models import ContentType

    ct = ContentType.objects.get_for_model(Inventario)
    perm_costumi, _ = Permission.objects.get_or_create(
        content_type=ct,
        codename=GESTISCE_COSTUMI_CODENAME,
        defaults={'name': 'Può gestire costumi'},
    )
    perm_utenti, _ = Permission.objects.get_or_create(
        content_type=ct,
        codename=GESTISCE_UTENTI_CODENAME,
        defaults={'name': 'Può gestire utenti'},
    )
    amministratori, _ = Group.objects.get_or_create(name=AMMINISTRATORI_GROUP)
    amministratori.permissions.add(perm_costumi, perm_utenti)
    gestori, _ = Group.objects.get_or_create(name=GESTORI_COSTUMI_GROUP)
    gestori.permissions.add(perm_costumi)
    Group.objects.get_or_create(name=COLLABORATORI_GROUP)
    return amministratori, gestori


def grant_gestore(user):
    """Add user to Gestori costumi (permission from migration 0011)."""
    _ensure_role_groups()
    set_user_role(user, ROLE_GESTORE_COSTUMI)
    return user


def grant_amministratore(user):
    """Add user to Amministratori (gestisce_utenti + gestisce_costumi)."""
    _ensure_role_groups()
    set_user_role(user, ROLE_AMMINISTRATORE)
    return user


def grant_collaboratore(user):
    """Add user to Collaboratori (no management permissions)."""
    _ensure_role_groups()
    set_user_role(user, ROLE_COLLABORATORE)
    return user


class HealthEndpointTests(TestCase):
    def test_health_returns_ok_without_auth(self):
        response = self.client.get(reverse('wardrobe:health'))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'ok')
        self.assertIn('deployed_at', data)
        self.assertIsInstance(data['deployed_at'], str)
        self.assertTrue(data['deployed_at'])

    def test_health_includes_commit_when_env_set(self):
        with mock.patch.dict(os.environ, {'RENDER_GIT_COMMIT': 'abc123def'}):
            response = self.client.get(reverse('wardrobe:health'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json().get('commit'), 'abc123def')


class SessionRefreshTests(TestCase):
    """Il telefono riapre l'app a backend freddo: l'access token è già scaduto."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='fra', password='secret-pass-9')
        self.client = APIClient()

    def test_login_returns_refresh_and_short_lived_access(self):
        response = self.client.post(
            reverse('wardrobe:login'),
            {'username': 'fra', 'password': 'secret-pass-9'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        access = AccessToken(response.data['access'])
        refresh = RefreshToken(response.data['refresh'])
        self.assertEqual(access['exp'] - access['iat'], 10 * 60)
        self.assertEqual(refresh['exp'] - refresh['iat'], 30 * 24 * 60 * 60)

    def test_refresh_issues_an_access_token_accepted_by_me(self):
        login = self.client.post(
            reverse('wardrobe:login'),
            {'username': 'fra', 'password': 'secret-pass-9'},
            format='json',
        )
        response = self.client.post(
            reverse('wardrobe:token-refresh'),
            {'refresh': login.data['refresh']},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        me = self.client.get(reverse('wardrobe:me'))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data['username'], 'fra')

    def test_refresh_rejects_invalid_token(self):
        response = self.client.post(
            reverse('wardrobe:token-refresh'),
            {'refresh': 'not-a-token'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_login_rejects_wrong_password(self):
        response = self.client.post(
            reverse('wardrobe:login'),
            {'username': 'fra', 'password': 'wrong'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn('access', response.data)


class PrepareCostumeImageTests(TestCase):
    def test_downscales_long_edge_and_returns_jpeg(self):
        raw = _png_bytes(2400, 1200)
        data, content_type = prepare_costume_image(raw, 'image/png')
        self.assertEqual(content_type, 'image/jpeg')
        with Image.open(BytesIO(data)) as img:
            self.assertEqual(img.format, 'JPEG')
            self.assertEqual(max(img.size), IMMAGINE_MAX_EDGE)
            self.assertEqual(img.size, (1600, 800))

    def test_does_not_upscale_small_images(self):
        raw = _png_bytes(400, 300)
        data, _content_type = prepare_costume_image(raw, 'image/png')
        with Image.open(BytesIO(data)) as img:
            self.assertEqual(img.size, (400, 300))

    def test_rejects_unsupported_type(self):
        with self.assertRaises(ImagePrepareError):
            prepare_costume_image(b'not-an-image', 'image/gif')


class CostumeImageUploadTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = grant_gestore(User.objects.create_user(username='foto', password='foto-pass'))
        self.costume = Inventario.objects.create(
            codice='00999',
            nome='Costume test foto',
            categoria=Inventario.Categoria.SANTI,
        )

    def test_put_immagine_resizes_oversized_upload(self):
        raw = _png_bytes(2000, 1000)
        upload = SimpleUploadedFile('big.png', raw, content_type='image/png')
        client = APIClient()
        token = RefreshToken.for_user(self.user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')
        response = client.put(
            reverse('wardrobe:costumi-immagine', kwargs={'pk': self.costume.pk}),
            data={'file': upload},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['has_immagine'])
        foto = FotoCostume.objects.get(costume=self.costume, ordine=0)
        self.assertEqual(foto.immagine_content_type, 'image/jpeg')
        with Image.open(BytesIO(bytes(foto.immagine))) as img:
            self.assertEqual(max(img.size), IMMAGINE_MAX_EDGE)

    def test_multi_foto_add_set_principale_delete(self):
        client = APIClient()
        token = RefreshToken.for_user(self.user)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

        first = SimpleUploadedFile('a.png', _png_bytes(100, 80, (1, 2, 3)), content_type='image/png')
        second = SimpleUploadedFile('b.png', _png_bytes(120, 90, (4, 5, 6)), content_type='image/png')

        r1 = client.post(
            reverse('wardrobe:costumi-foto-list-create', kwargs={'pk': self.costume.pk}),
            data={'file': first},
            format='multipart',
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r1.json()['ordine'], 0)
        self.assertTrue(r1.json()['is_principale'])
        foto1_id = r1.json()['id']

        r2 = client.post(
            reverse('wardrobe:costumi-foto-list-create', kwargs={'pk': self.costume.pk}),
            data={'file': second},
            format='multipart',
        )
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r2.json()['ordine'], 1)
        foto2_id = r2.json()['id']

        set_prin = client.post(
            reverse(
                'wardrobe:costumi-foto-principale',
                kwargs={'pk': self.costume.pk, 'foto_id': foto2_id},
            ),
        )
        self.assertEqual(set_prin.status_code, 200)
        foto_ids = [f['id'] for f in set_prin.json()['foto']]
        self.assertEqual(foto_ids[0], foto2_id)
        self.assertTrue(set_prin.json()['foto'][0]['is_principale'])

        # Legacy thumbnail endpoint serves principale
        thumb = client.get(reverse('wardrobe:costumi-immagine', kwargs={'pk': self.costume.pk}))
        self.assertEqual(thumb.status_code, 200)
        self.assertEqual(thumb['Content-Type'], 'image/jpeg')

        delete = client.delete(
            reverse(
                'wardrobe:costumi-foto-detail',
                kwargs={'pk': self.costume.pk, 'foto_id': foto2_id},
            ),
        )
        self.assertEqual(delete.status_code, 204)
        remaining = list(FotoCostume.objects.filter(costume=self.costume).order_by('ordine'))
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].pk, foto1_id)
        self.assertEqual(remaining[0].ordine, 0)


class ListeApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username='owner', password='pass')
        self.other = User.objects.create_user(username='other', password='pass')
        self.costume = Inventario.objects.create(
            codice='00111',
            nome='Costume lista',
            categoria=Inventario.Categoria.PROFETI,
        )
        self.client = APIClient()

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def test_create_and_read_lista_with_voce(self):
        self._auth(self.owner)
        response = self.client.post(
            reverse('wardrobe:liste-list-create'),
            data={
                'nome': 'Presepe 2026',
                'note': 'Prove',
                'data_inizio': '2026-12-10',
                'data_fine': '2026-12-25',
                'voci': [
                    {
                        'costume': self.costume.id,
                        'personaggio': 'Giuseppe',
                        'taglia': 'M',
                        'ordine': 0,
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['nome'], 'Presepe 2026')
        self.assertEqual(data['data_inizio'], '2026-12-10')
        self.assertEqual(data['data_fine'], '2026-12-25')
        self.assertEqual(data['voci_count'], 1)
        self.assertEqual(data['voci'][0]['personaggio'], 'Giuseppe')
        self.assertTrue(data['can_edit'])

        detail = self.client.get(reverse('wardrobe:liste-detail', kwargs={'pk': data['id']}))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['voci'][0]['costume_codice'], '00111')
        self.assertEqual(detail.json()['data_inizio'], '2026-12-10')

    def test_lista_periodo_optional_and_validated(self):
        self._auth(self.owner)
        ok = self.client.post(
            reverse('wardrobe:liste-list-create'),
            data={'nome': 'Senza date'},
            format='json',
        )
        self.assertEqual(ok.status_code, 201)
        self.assertIsNone(ok.json()['data_inizio'])
        self.assertIsNone(ok.json()['data_fine'])

        bad = self.client.post(
            reverse('wardrobe:liste-list-create'),
            data={
                'nome': 'Date invertite',
                'data_inizio': '2026-12-25',
                'data_fine': '2026-12-10',
            },
            format='json',
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn('data_fine', bad.json())

        lista_id = ok.json()['id']
        cleared = self.client.patch(
            reverse('wardrobe:liste-detail', kwargs={'pk': lista_id}),
            data={
                'data_inizio': '2026-01-01',
                'data_fine': '2026-01-05',
            },
            format='json',
        )
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.json()['data_inizio'], '2026-01-01')

        nulled = self.client.patch(
            reverse('wardrobe:liste-detail', kwargs={'pk': lista_id}),
            data={'data_inizio': None, 'data_fine': None},
            format='json',
        )
        self.assertEqual(nulled.status_code, 200)
        self.assertIsNone(nulled.json()['data_inizio'])
        self.assertIsNone(nulled.json()['data_fine'])

    def test_non_creator_cannot_update_or_delete(self):
        lista = Lista.objects.create(nome='Mia lista', creata_da=self.owner)
        self._auth(self.other)

        patch = self.client.patch(
            reverse('wardrobe:liste-detail', kwargs={'pk': lista.pk}),
            data={'nome': 'Hack'},
            format='json',
        )
        self.assertEqual(patch.status_code, 403)

        delete = self.client.delete(reverse('wardrobe:liste-detail', kwargs={'pk': lista.pk}))
        self.assertEqual(delete.status_code, 403)
        self.assertTrue(Lista.objects.filter(pk=lista.pk).exists())

    def test_append_voce_at_end_with_max_ordine_plus_one(self):
        lista = Lista.objects.create(nome='Append test', creata_da=self.owner)
        VoceLista.objects.create(
            lista=lista,
            costume=self.costume,
            personaggio='Primo',
            ordine=3,
        )
        other = Inventario.objects.create(
            codice='00112',
            nome='Secondo costume',
            categoria=Inventario.Categoria.SANTI,
        )
        self._auth(self.owner)
        response = self.client.post(
            reverse('wardrobe:liste-voce-append', kwargs={'pk': lista.pk}),
            data={
                'costume': other.id,
                'taglia': 'L',
                'personaggio': 'Secondo',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['voci_count'], 2)
        self.assertEqual(data['voci'][-1]['personaggio'], 'Secondo')
        self.assertEqual(data['voci'][-1]['ordine'], 4)
        self.assertEqual(data['voci'][-1]['taglia'], 'L')

    def test_append_voce_forbidden_for_non_editor(self):
        lista = Lista.objects.create(nome='Privata', creata_da=self.owner)
        self._auth(self.other)
        response = self.client.post(
            reverse('wardrobe:liste-voce-append', kwargs={'pk': lista.pk}),
            data={'costume': self.costume.id},
            format='json',
        )
        self.assertEqual(response.status_code, 403)


class CategorieApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = grant_gestore(User.objects.create_user(username='cat-user', password='pass'))
        self.staff = User.objects.create_user(
            username='cat-staff',
            password='pass',
            is_staff=True,
        )
        self.limited = User.objects.create_user(username='cat-limited', password='pass')
        self.client = APIClient()
        # Seed migration creates defaults; ensure at least one known row for tests.
        self.existing, _ = Categoria.objects.get_or_create(
            slug='profeti',
            defaults={'nome': 'Profeti', 'ordine': 1},
        )

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def test_gestore_can_create_categoria(self):
        self._auth(self.user)
        response = self.client.post(
            reverse('wardrobe:categorie-list-create'),
            data={'nome': 'Pastori'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['nome'], 'Pastori')
        self.assertEqual(data['slug'], 'pastori')
        self.assertEqual(data['count'], 0)
        self.assertTrue(data['can_delete'])
        self.assertTrue(Categoria.objects.filter(slug='pastori').exists())

    def test_rename_categoria_keeps_slug(self):
        self._auth(self.user)
        response = self.client.patch(
            reverse('wardrobe:categorie-detail', kwargs={'slug': self.existing.slug}),
            data={'nome': 'Profeti Antichi'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['slug'], 'profeti')
        self.assertEqual(data['nome'], 'Profeti Antichi')

    def test_delete_unused_allowed_for_gestore(self):
        Categoria.objects.create(slug='temporanea', nome='Temporanea', ordine=99)
        self._auth(self.user)
        response = self.client.delete(
            reverse('wardrobe:categorie-detail', kwargs={'slug': 'temporanea'}),
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Categoria.objects.filter(slug='temporanea').exists())

    def test_delete_used_returns_400_for_gestore(self):
        Inventario.objects.create(
            codice='00221',
            nome='Costume categoria',
            categoria='profeti',
        )
        self._auth(self.user)
        response = self.client.delete(
            reverse('wardrobe:categorie-detail', kwargs={'slug': 'profeti'}),
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Categoria.objects.filter(slug='profeti').exists())

    def test_limited_user_cannot_create_categoria(self):
        self._auth(self.limited)
        response = self.client.post(
            reverse('wardrobe:categorie-list-create'),
            data={'nome': 'Hack'},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_new_categoria_usable_on_costume_create(self):
        self._auth(self.user)
        created = self.client.post(
            reverse('wardrobe:categorie-list-create'),
            data={'nome': 'Angeli'},
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        slug = created.json()['slug']

        costume = self.client.post(
            reverse('wardrobe:costumi-list-create'),
            data={
                'nome': 'Angelo custode',
                'categoria': slug,
                'taglie_stock': [{'taglia': 'M', 'quantita': 1}],
            },
            format='json',
        )
        self.assertEqual(costume.status_code, 201)
        self.assertEqual(costume.json()['categoria'], slug)

        meta = self.client.get(reverse('wardrobe:costumi-meta'))
        self.assertEqual(meta.status_code, 200)
        labels = {row['categoria']: row['label'] for row in meta.json()['categorie']}
        self.assertEqual(labels.get(slug), 'Angeli')


class GestoriCostumiPermissionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.gestore = grant_gestore(
            User.objects.create_user(username='gestore', password='pass')
        )
        self.limited = User.objects.create_user(username='limitato', password='pass')
        self.staff = User.objects.create_user(
            username='staffer',
            password='pass',
            is_staff=True,
        )
        Categoria.objects.get_or_create(
            slug='santi',
            defaults={'nome': 'Santi', 'ordine': 2},
        )
        self.costume = Inventario.objects.create(
            codice='00333',
            nome='Costume permessi',
            categoria='santi',
        )
        from .models import InventarioTaglia
        InventarioTaglia.objects.create(costume=self.costume, taglia='M', quantita=2)
        self.client = APIClient()

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def test_me_exposes_can_manage_costumi(self):
        self._auth(self.gestore)
        ok = self.client.get(reverse('wardrobe:me'))
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()['can_manage_costumi'])
        self.assertFalse(ok.json()['can_manage_users'])
        self.assertEqual(ok.json()['ruolo'], ROLE_GESTORE_COSTUMI)
        self.assertEqual(ok.json()['username'], 'gestore')

        self._auth(self.limited)
        limited = self.client.get(reverse('wardrobe:me'))
        self.assertEqual(limited.status_code, 200)
        self.assertFalse(limited.json()['can_manage_costumi'])
        self.assertFalse(limited.json()['can_manage_users'])
        self.assertEqual(limited.json()['ruolo'], ROLE_COLLABORATORE)

        self._auth(self.staff)
        staff = self.client.get(reverse('wardrobe:me'))
        self.assertTrue(staff.json()['can_manage_costumi'])
        self.assertTrue(staff.json()['can_manage_users'])
        self.assertEqual(staff.json()['ruolo'], ROLE_AMMINISTRATORE)

    def test_limited_can_view_costumi_but_not_create(self):
        self._auth(self.limited)
        listing = self.client.get(reverse('wardrobe:costumi-list-create'))
        self.assertEqual(listing.status_code, 200)

        created = self.client.post(
            reverse('wardrobe:costumi-list-create'),
            data={
                'nome': 'Hack costume',
                'categoria': 'santi',
                'taglie_stock': [{'taglia': 'S', 'quantita': 1}],
            },
            format='json',
        )
        self.assertEqual(created.status_code, 403)

    def test_limited_cannot_upload_foto_or_prenotare(self):
        self._auth(self.limited)
        upload = SimpleUploadedFile('x.png', _png_bytes(40, 40), content_type='image/png')
        foto = self.client.post(
            reverse('wardrobe:costumi-foto-list-create', kwargs={'pk': self.costume.pk}),
            data={'file': upload},
            format='multipart',
        )
        self.assertEqual(foto.status_code, 403)

        prenota = self.client.post(
            reverse('wardrobe:prenotazioni-list-create'),
            data={
                'costume': self.costume.id,
                'taglia': 'M',
                'data_inizio': '2026-12-20',
                'data_fine': '2026-12-22',
            },
            format='json',
        )
        self.assertEqual(prenota.status_code, 403)

    def test_limited_can_manage_own_liste(self):
        self._auth(self.limited)
        created = self.client.post(
            reverse('wardrobe:liste-list-create'),
            data={'nome': 'Mia lista limitata'},
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        lista_id = created.json()['id']
        self.assertTrue(created.json()['can_edit'])

        patched = self.client.patch(
            reverse('wardrobe:liste-detail', kwargs={'pk': lista_id}),
            data={'note': 'ok'},
            format='json',
        )
        self.assertEqual(patched.status_code, 200)

    def test_gestore_can_create_costume_and_prenotare(self):
        self._auth(self.gestore)
        costume = self.client.post(
            reverse('wardrobe:costumi-list-create'),
            data={
                'nome': 'Nuovo gestito',
                'categoria': 'santi',
                'taglie_stock': [{'taglia': 'L', 'quantita': 1}],
            },
            format='json',
        )
        self.assertEqual(costume.status_code, 201)

        prenota = self.client.post(
            reverse('wardrobe:prenotazioni-list-create'),
            data={
                'costume': self.costume.id,
                'taglia': 'M',
                'data_inizio': '2026-12-20',
                'data_fine': '2026-12-22',
            },
            format='json',
        )
        self.assertEqual(prenota.status_code, 201)


class PrestitoApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.gestore = grant_gestore(User.objects.create_user(username='prestito-g', password='pass'))
        self.limited = User.objects.create_user(username='prestito-l', password='pass')
        Categoria.objects.get_or_create(slug='apostoli', defaults={'nome': 'Apostoli', 'ordine': 3})
        self.costume = Inventario.objects.create(
            codice='00401',
            nome='Tunica prestito',
            categoria='apostoli',
        )
        self.client = APIClient()

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def test_existing_default_is_proprieta(self):
        self._auth(self.limited)
        detail = self.client.get(reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}))
        self.assertEqual(detail.status_code, 200)
        data = detail.json()
        self.assertEqual(data['stato_prestito'], 'proprieta')
        self.assertEqual(data['stato_prestito_label'], 'Di proprietà')
        self.assertEqual(data['movimenti_prestito'], [])

    def test_gestore_can_set_affidato_and_history(self):
        self._auth(self.gestore)
        patched = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={
                'stato_prestito': 'affidato',
                'prestito_ente': 'Parrocchia San Luca',
                'prestito_data_inizio': '2026-01-10',
                'prestito_indeterminato': True,
                'prestito_note': 'Da restituire a richiesta',
            },
            format='json',
        )
        self.assertEqual(patched.status_code, 200, patched.content)
        data = patched.json()
        self.assertEqual(data['stato_prestito'], 'affidato')
        self.assertEqual(data['prestito_ente'], 'Parrocchia San Luca')
        self.assertTrue(data['prestito_indeterminato'])
        self.assertIsNone(data['prestito_data_fine'])
        self.assertEqual(len(data['movimenti_prestito']), 1)
        movimento = data['movimenti_prestito'][0]
        self.assertEqual(movimento['stato'], 'affidato')
        self.assertEqual(movimento['ente'], 'Parrocchia San Luca')
        self.assertEqual(movimento['registrato_da_username'], 'prestito-g')
        self.assertEqual(MovimentoPrestito.objects.filter(costume=self.costume).count(), 1)

    def test_prestato_requires_ente(self):
        self._auth(self.gestore)
        bad = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'stato_prestito': 'prestato', 'prestito_ente': ''},
            format='json',
        )
        self.assertEqual(bad.status_code, 400)

    def test_filter_by_prestito_status(self):
        self.costume.stato_prestito = Inventario.StatoPrestito.PRESTATO
        self.costume.prestito_ente = 'Teatro X'
        self.costume.save()
        other = Inventario.objects.create(
            codice='00402',
            nome='Altro',
            categoria='apostoli',
            stato_prestito=Inventario.StatoPrestito.PROPRIETA,
        )
        self._auth(self.limited)
        filtered = self.client.get(
            reverse('wardrobe:costumi-list-create'),
            {'prestito': 'prestato'},
        )
        self.assertEqual(filtered.status_code, 200)
        ids = {row['id'] for row in filtered.json()['results']}
        self.assertIn(self.costume.id, ids)
        self.assertNotIn(other.id, ids)

    def test_limited_can_view_but_not_edit_prestito(self):
        self._auth(self.limited)
        listing = self.client.get(reverse('wardrobe:costumi-list-create'))
        self.assertEqual(listing.status_code, 200)
        denied = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={
                'stato_prestito': 'affidato',
                'prestito_ente': 'Hack',
            },
            format='json',
        )
        self.assertEqual(denied.status_code, 403)

    def test_meta_includes_prestito_facets(self):
        self._auth(self.gestore)
        meta = self.client.get(reverse('wardrobe:costumi-meta'))
        self.assertEqual(meta.status_code, 200)
        stati = {row['stato'] for row in meta.json()['prestito']}
        self.assertEqual(stati, {'proprieta', 'affidato', 'prestato'})


class TagApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.gestore = grant_gestore(User.objects.create_user(username='tag-g', password='pass'))
        self.limited = User.objects.create_user(username='tag-l', password='pass')
        Categoria.objects.get_or_create(slug='profeti', defaults={'nome': 'Profeti', 'ordine': 1})
        self.costume = Inventario.objects.create(
            codice='00501',
            nome='Mantello tag',
            categoria='profeti',
            descrizione='blu scuro',
        )
        self.client = APIClient()

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def test_gestore_can_create_and_assign_tags(self):
        self._auth(self.gestore)
        created = self.client.post(
            reverse('wardrobe:tags-list-create'),
            data={'nome': 'Epoca romana'},
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()['nome'], 'Epoca romana')

        patched = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'tags': ['Epoca romana', 'Lino']},
            format='json',
        )
        self.assertEqual(patched.status_code, 200, patched.content)
        names = {t['nome'] for t in patched.json()['tags']}
        self.assertEqual(names, {'Epoca romana', 'Lino'})
        self.assertEqual(Tag.objects.count(), 2)

    def test_case_insensitive_unique_and_reuse(self):
        self._auth(self.gestore)
        first = self.client.post(
            reverse('wardrobe:tags-list-create'),
            data={'nome': 'Velluto'},
            format='json',
        )
        self.assertEqual(first.status_code, 201)
        dup = self.client.post(
            reverse('wardrobe:tags-list-create'),
            data={'nome': 'velluto'},
            format='json',
        )
        self.assertEqual(dup.status_code, 400)

        patched = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'tags': ['VELLUTO', 'Nuovo']},
            format='json',
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(Tag.objects.count(), 2)
        self.assertEqual(
            {t['nome'].casefold() for t in patched.json()['tags']},
            {'velluto', 'nuovo'},
        )

    def test_rejects_size_as_tag(self):
        self._auth(self.gestore)
        for nome in ('S', 'm', 'XL'):
            response = self.client.post(
                reverse('wardrobe:tags-list-create'),
                data={'nome': nome},
                format='json',
            )
            self.assertEqual(response.status_code, 400, nome)

        denied = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'tags': ['L']},
            format='json',
        )
        self.assertEqual(denied.status_code, 400)

    def test_search_and_filter_by_tag(self):
        self._auth(self.gestore)
        tag = Tag.objects.create(nome='Cerimonia')
        self.costume.tags.add(tag)
        other = Inventario.objects.create(
            codice='00502',
            nome='Altro senza tag',
            categoria='profeti',
        )

        self._auth(self.limited)
        by_q = self.client.get(reverse('wardrobe:costumi-list-create'), {'q': 'cerimo'})
        self.assertEqual(by_q.status_code, 200)
        ids_q = {row['id'] for row in by_q.json()['results']}
        self.assertIn(self.costume.id, ids_q)
        self.assertNotIn(other.id, ids_q)

        by_tag = self.client.get(
            reverse('wardrobe:costumi-list-create'),
            {'tag': str(tag.id)},
        )
        self.assertEqual(by_tag.status_code, 200)
        ids_tag = {row['id'] for row in by_tag.json()['results']}
        self.assertEqual(ids_tag, {self.costume.id})

        by_name = self.client.get(
            reverse('wardrobe:costumi-list-create'),
            {'tag': 'Cerimonia'},
        )
        self.assertEqual(by_name.status_code, 200)
        self.assertEqual({row['id'] for row in by_name.json()['results']}, {self.costume.id})

    def test_limited_can_list_tags_but_not_mutate(self):
        Tag.objects.create(nome='Visibile')
        self._auth(self.limited)
        listing = self.client.get(reverse('wardrobe:tags-list-create'))
        self.assertEqual(listing.status_code, 200)
        self.assertTrue(any(row['nome'] == 'Visibile' for row in listing.json()))

        create = self.client.post(
            reverse('wardrobe:tags-list-create'),
            data={'nome': 'Hack'},
            format='json',
        )
        self.assertEqual(create.status_code, 403)

    def test_gestore_rename_and_delete_tag(self):
        tag = Tag.objects.create(nome='Vecchio')
        self.costume.tags.add(tag)
        self._auth(self.gestore)
        renamed = self.client.patch(
            reverse('wardrobe:tags-detail', kwargs={'pk': tag.pk}),
            data={'nome': 'Nuovo nome'},
            format='json',
        )
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()['nome'], 'Nuovo nome')

        deleted = self.client.delete(reverse('wardrobe:tags-detail', kwargs={'pk': tag.pk}))
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(Tag.objects.filter(pk=tag.pk).exists())
        self.costume.refresh_from_db()
        self.assertEqual(self.costume.tags.count(), 0)

    def test_lista_voce_includes_costume_tags(self):
        tag = Tag.objects.create(nome='Coro')
        self.costume.tags.add(tag)
        self._auth(self.gestore)
        created = self.client.post(
            reverse('wardrobe:liste-list-create'),
            data={
                'nome': 'Lista con tag',
                'voci': [{'costume': self.costume.id, 'personaggio': 'Re'}],
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        voce = created.json()['voci'][0]
        self.assertEqual(voce['costume_tags'], [{'id': tag.id, 'nome': 'Coro'}])

    def test_meta_includes_tags(self):
        Tag.objects.create(nome='MetaTag')
        self._auth(self.limited)
        meta = self.client.get(reverse('wardrobe:costumi-meta'))
        self.assertEqual(meta.status_code, 200)
        names = {row['nome'] for row in meta.json()['tags']}
        self.assertIn('MetaTag', names)


class UtentiRoleManagementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        _ensure_role_groups()
        self.admin_user = grant_amministratore(
            User.objects.create_user(
                username='capo',
                password='pass-capo',
                first_name='Capo',
                last_name='Admin',
            )
        )
        self.admin2 = grant_amministratore(
            User.objects.create_user(username='vice', password='pass-vice')
        )
        self.gestore = grant_gestore(
            User.objects.create_user(username='gestore2', password='pass')
        )
        self.collab = grant_collaboratore(
            User.objects.create_user(username='collab', password='pass')
        )
        self.staff = User.objects.create_user(
            username='staffer2',
            password='pass',
            is_staff=True,
        )
        self.client = APIClient()

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def test_utenti_list_forbidden_without_permission(self):
        self._auth(self.gestore)
        response = self.client.get(reverse('wardrobe:utenti-list-create'))
        self.assertEqual(response.status_code, 403)

        self._auth(self.collab)
        response = self.client.get(reverse('wardrobe:utenti-list-create'))
        self.assertEqual(response.status_code, 403)

    def test_amministratore_can_list_and_create_user(self):
        self._auth(self.admin_user)
        listing = self.client.get(reverse('wardrobe:utenti-list-create'))
        self.assertEqual(listing.status_code, 200)
        usernames = {row['username'] for row in listing.json()}
        self.assertIn('capo', usernames)
        self.assertIn('collab', usernames)

        created = self.client.post(
            reverse('wardrobe:utenti-list-create'),
            data={
                'username': 'nuovo',
                'first_name': 'Nuovo',
                'last_name': 'Utente',
                'email': 'nuovo@example.com',
                'ruolo': ROLE_COLLABORATORE,
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        body = created.json()
        self.assertEqual(body['username'], 'nuovo')
        self.assertEqual(body['ruolo'], ROLE_COLLABORATORE)
        self.assertTrue(body['is_active'])
        self.assertFalse(body['is_staff'])
        self.assertIn('password', body)
        self.assertTrue(body['password'])

        User = get_user_model()
        user = User.objects.get(username='nuovo')
        self.assertTrue(user.check_password(body['password']))
        self.assertEqual(get_user_role(user), ROLE_COLLABORATORE)

    def test_create_with_explicit_password(self):
        self._auth(self.admin_user)
        created = self.client.post(
            reverse('wardrobe:utenti-list-create'),
            data={
                'username': 'conpass',
                'ruolo': ROLE_GESTORE_COSTUMI,
                'password': 'PasswordSicura99',
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()['password'], 'PasswordSicura99')
        self.assertEqual(created.json()['ruolo'], ROLE_GESTORE_COSTUMI)

    def test_cannot_edit_staff_user(self):
        self._auth(self.admin_user)
        patched = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.staff.pk}),
            data={'first_name': 'Hack'},
            format='json',
        )
        self.assertEqual(patched.status_code, 403)

    def test_cannot_deactivate_self(self):
        self._auth(self.admin_user)
        patched = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.admin_user.pk}),
            data={'is_active': False},
            format='json',
        )
        self.assertEqual(patched.status_code, 400)

    def test_cannot_remove_own_amministratore(self):
        self._auth(self.admin_user)
        patched = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.admin_user.pk}),
            data={'ruolo': ROLE_GESTORE_COSTUMI},
            format='json',
        )
        self.assertEqual(patched.status_code, 400)

    def test_must_keep_one_active_amministratore(self):
        self._auth(self.admin_user)
        demoted = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.admin2.pk}),
            data={'ruolo': ROLE_GESTORE_COSTUMI},
            format='json',
        )
        self.assertEqual(demoted.status_code, 200)
        self.admin_user.refresh_from_db()
        self.admin2.refresh_from_db()
        self.assertEqual(get_user_role(self.admin2), ROLE_GESTORE_COSTUMI)

        # Staff can manage users but must not remove the last Amministratore.
        self._auth(self.staff)
        deactivate_last = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.admin_user.pk}),
            data={'is_active': False},
            format='json',
        )
        self.assertEqual(deactivate_last.status_code, 400)

        demote_last = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.admin_user.pk}),
            data={'ruolo': ROLE_COLLABORATORE},
            format='json',
        )
        self.assertEqual(demote_last.status_code, 400)

    def test_reimposta_password_and_toggle_active(self):
        self._auth(self.admin_user)
        reset = self.client.post(
            reverse('wardrobe:utenti-reimposta-password', kwargs={'pk': self.collab.pk}),
            data={},
            format='json',
        )
        self.assertEqual(reset.status_code, 200)
        new_password = reset.json()['password']
        self.assertTrue(new_password)
        self.collab.refresh_from_db()
        self.assertTrue(self.collab.check_password(new_password))

        deactivated = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.collab.pk}),
            data={'is_active': False},
            format='json',
        )
        self.assertEqual(deactivated.status_code, 200)
        self.assertFalse(deactivated.json()['is_active'])

        reactivated = self.client.patch(
            reverse('wardrobe:utenti-detail', kwargs={'pk': self.collab.pk}),
            data={'is_active': True},
            format='json',
        )
        self.assertEqual(reactivated.status_code, 200)
        self.assertTrue(reactivated.json()['is_active'])

    def test_genera_password_endpoint(self):
        self._auth(self.admin_user)
        response = self.client.post(reverse('wardrobe:utenti-genera-password'))
        self.assertEqual(response.status_code, 200)
        password = response.json()['password']
        self.assertRegex(password, r'^[A-Z][a-z]+-[A-Z][a-z]+-\d{3}$')

    def test_cambia_password_for_any_user(self):
        self._auth(self.collab)
        bad = self.client.post(
            reverse('wardrobe:me-cambia-password'),
            data={'current_password': 'wrong', 'new_password': 'NuovaPassword88'},
            format='json',
        )
        self.assertEqual(bad.status_code, 400)

        ok = self.client.post(
            reverse('wardrobe:me-cambia-password'),
            data={'current_password': 'pass', 'new_password': 'NuovaPassword88'},
            format='json',
        )
        self.assertEqual(ok.status_code, 200)
        self.collab.refresh_from_db()
        self.assertTrue(self.collab.check_password('NuovaPassword88'))

    def test_readable_password_helper(self):
        password = generate_readable_password()
        self.assertRegex(password, r'^[A-Z][a-z]+-[A-Z][a-z]+-\d{3}$')

    def test_role_legend_endpoint(self):
        self._auth(self.admin_user)
        response = self.client.get(reverse('wardrobe:utenti-ruoli'))
        self.assertEqual(response.status_code, 200)
        codes = [row['ruolo'] for row in response.json()]
        self.assertEqual(
            codes,
            [ROLE_AMMINISTRATORE, ROLE_GESTORE_COSTUMI, ROLE_COLLABORATORE],
        )

    def test_me_exposes_can_manage_users_for_amministratore(self):
        self._auth(self.admin_user)
        me = self.client.get(reverse('wardrobe:me'))
        self.assertEqual(me.status_code, 200)
        self.assertTrue(me.json()['can_manage_users'])
        self.assertTrue(me.json()['can_manage_costumi'])
        self.assertEqual(me.json()['ruolo'], ROLE_AMMINISTRATORE)
        self.assertEqual(me.json()['ruolo_label'], 'Amministratore')


class CollocazioneApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.gestore = grant_gestore(
            User.objects.create_user(username='armadio-g', password='pass')
        )
        self.limited = grant_collaboratore(
            User.objects.create_user(username='armadio-l', password='pass')
        )
        Categoria.objects.get_or_create(
            slug='santi',
            defaults={'nome': 'Santi', 'ordine': 2},
        )
        self.costume = Inventario.objects.create(
            codice='00701',
            nome='Tunica custodita',
            categoria='santi',
        )
        self.client = APIClient()

    def _auth(self, user):
        token = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def _create(self, **extra):
        payload = {
            'nome': 'Costume nuovo',
            'categoria': 'santi',
            'taglie_stock': [{'taglia': 'M', 'quantita': 1}],
        }
        payload.update(extra)
        return self.client.post(
            reverse('wardrobe:costumi-list-create'),
            data=payload,
            format='json',
        )

    def test_seed_keeps_codice_and_starts_with_empty_collocazione(self):
        maria = Inventario.objects.get(codice='00001')
        self.assertEqual(maria.nome, 'Tunica di Maria Vergine')
        self.assertEqual(maria.codice_armadio, '')
        self.assertEqual(maria.luogo_custodia, '')
        self.assertEqual(self.costume.codice, '00701')
        self.assertEqual(self.costume.codice_armadio, '')
        self.assertEqual(self.costume.luogo_custodia, '')

    def test_create_normalizes_and_keeps_progressive_codice(self):
        self._auth(self.gestore)
        created = self._create(
            codice_armadio='  a1 ',
            luogo_custodia='  Casa di Francesco  ',
        )
        self.assertEqual(created.status_code, 201, created.content)
        data = created.json()
        self.assertRegex(data['codice'], r'^\d{5}$')
        self.assertNotEqual(data['codice'], 'A1')
        self.assertEqual(data['codice_armadio'], 'A1')
        self.assertEqual(data['luogo_custodia'], 'Casa di Francesco')

        stored = Inventario.objects.get(pk=data['id'])
        self.assertEqual(stored.codice, data['codice'])
        self.assertEqual(stored.codice_armadio, 'A1')
        self.assertEqual(stored.luogo_custodia, 'Casa di Francesco')
        self.assertEqual(Inventario.objects.get(codice='00001').codice, '00001')

    def test_same_wardrobe_code_is_not_unique(self):
        self._auth(self.gestore)
        first = self._create(nome='Primo', codice_armadio='AA', luogo_custodia='Chiesa Madre')
        second = self._create(nome='Secondo', codice_armadio='aa', luogo_custodia='Chiesa Madre')
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 201, second.content)
        self.assertEqual(first.json()['codice_armadio'], 'AA')
        self.assertEqual(second.json()['codice_armadio'], 'AA')
        self.assertNotEqual(first.json()['codice'], second.json()['codice'])
        self.assertEqual(
            Inventario.objects.filter(codice_armadio='AA').count(),
            2,
        )

    def test_empty_collocazione_is_allowed(self):
        self._auth(self.gestore)
        created = self._create(codice_armadio='', luogo_custodia='   ')
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()['codice_armadio'], '')
        self.assertEqual(created.json()['luogo_custodia'], '')

        omitted = self._create(nome='Senza campi')
        self.assertEqual(omitted.status_code, 201, omitted.content)
        self.assertEqual(omitted.json()['codice_armadio'], '')
        self.assertEqual(omitted.json()['luogo_custodia'], '')

    def test_rejects_invalid_wardrobe_code(self):
        self._auth(self.gestore)
        blank = self._create(codice_armadio='  ')
        self.assertEqual(blank.status_code, 201, blank.content)
        self.assertEqual(blank.json()['codice_armadio'], '')

        for value in ('A', 'ABC', 'A!', 'A B', 'è1', 'A_', 'aa-'):
            response = self._create(nome=f'No {value}', codice_armadio=value)
            self.assertEqual(response.status_code, 400, response.content)
            self.assertEqual(
                response.json()['codice_armadio'],
                [Inventario.CODICE_ARMADIO_NON_VALIDO],
            )
        self.costume.refresh_from_db()
        self.assertEqual(self.costume.codice, '00701')

    def test_patch_saves_fields_without_changing_codice(self):
        self._auth(self.gestore)
        patched = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={
                'codice_armadio': 'b2',
                'luogo_custodia': 'Oratorio San Luigi',
            },
            format='json',
        )
        self.assertEqual(patched.status_code, 200, patched.content)
        data = patched.json()
        self.assertEqual(data['codice'], '00701')
        self.assertEqual(data['codice_armadio'], 'B2')
        self.assertEqual(data['luogo_custodia'], 'Oratorio San Luigi')

        only_name = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'nome': 'Tunica aggiornata'},
            format='json',
        )
        self.assertEqual(only_name.status_code, 200, only_name.content)
        self.assertEqual(only_name.json()['codice'], '00701')
        self.assertEqual(only_name.json()['codice_armadio'], 'B2')
        self.assertEqual(only_name.json()['luogo_custodia'], 'Oratorio San Luigi')

        cleared = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'codice_armadio': None, 'luogo_custodia': None},
            format='json',
        )
        self.assertEqual(cleared.status_code, 200, cleared.content)
        self.assertEqual(cleared.json()['codice_armadio'], '')
        self.assertEqual(cleared.json()['luogo_custodia'], '')
        self.assertEqual(cleared.json()['codice'], '00701')

    def test_limited_can_read_but_not_edit_collocazione(self):
        self.costume.codice_armadio = 'AA'
        self.costume.luogo_custodia = 'Chiesa Madre'
        self.costume.save(update_fields=['codice_armadio', 'luogo_custodia'])

        self._auth(self.limited)
        detail = self.client.get(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['codice_armadio'], 'AA')
        self.assertEqual(detail.json()['luogo_custodia'], 'Chiesa Madre')

        denied = self.client.patch(
            reverse('wardrobe:costumi-detail', kwargs={'pk': self.costume.pk}),
            data={'codice_armadio': 'ZZ', 'luogo_custodia': 'Altrove'},
            format='json',
        )
        self.assertEqual(denied.status_code, 403)
        self.costume.refresh_from_db()
        self.assertEqual(self.costume.codice_armadio, 'AA')
        self.assertEqual(self.costume.luogo_custodia, 'Chiesa Madre')
        self.assertEqual(self.costume.codice, '00701')

    def test_suggestions_are_distinct_and_skip_blanks(self):
        Inventario.objects.create(
            codice='00711',
            nome='Uno',
            categoria='santi',
            luogo_custodia='Chiesa di San Luca',
            codice_armadio='AA',
        )
        Inventario.objects.create(
            codice='00712',
            nome='Due',
            categoria='santi',
            luogo_custodia='chiesa di san luca',
            codice_armadio='AA',
        )
        Inventario.objects.create(
            codice='00713',
            nome='Tre',
            categoria='santi',
            luogo_custodia='Casa di Francesco',
            codice_armadio='Q7',
        )
        Inventario.objects.create(
            codice='00714',
            nome='Quattro',
            categoria='santi',
            luogo_custodia='Casa di Francesco',
            codice_armadio='Q7',
        )
        Inventario.objects.create(
            codice='00715',
            nome='Vuoto',
            categoria='santi',
            luogo_custodia='',
        )

        self.assertEqual(
            Inventario.luoghi_custodia_suggerimenti(),
            ['Casa di Francesco', 'Chiesa di San Luca'],
        )

        self._auth(self.limited)
        meta = self.client.get(reverse('wardrobe:costumi-meta'))
        self.assertEqual(meta.status_code, 200)
        self.assertEqual(
            meta.json()['luoghi_custodia'],
            ['Casa di Francesco', 'Chiesa di San Luca'],
        )

        found = self.client.get(
            reverse('wardrobe:costumi-list-create'),
            {'q': 'Francesco'},
        )
        ids = {row['id'] for row in found.json()['results']}
        self.assertTrue(
            ids.issuperset(
                set(
                    Inventario.objects.filter(luogo_custodia='Casa di Francesco')
                    .values_list('id', flat=True)
                )
            )
        )
        by_code = self.client.get(reverse('wardrobe:costumi-list-create'), {'q': 'q7'})
        self.assertEqual(
            {row['id'] for row in by_code.json()['results']},
            set(Inventario.objects.filter(codice_armadio='Q7').values_list('id', flat=True)),
        )

    def test_model_and_admin_reject_invalid_code(self):
        from django.core.exceptions import ValidationError

        from .admin import InventarioAdmin, InventarioAdminForm

        self.costume.codice_armadio = 'A!'
        with self.assertRaises(ValidationError) as raised:
            self.costume.full_clean()
        self.assertIn('codice_armadio', raised.exception.message_dict)
        self.assertEqual(
            raised.exception.message_dict['codice_armadio'],
            [Inventario.CODICE_ARMADIO_NON_VALIDO],
        )

        self.costume.codice_armadio = 'ab'
        self.costume.luogo_custodia = '  Casa mia  '
        self.costume.full_clean()
        self.assertEqual(self.costume.codice_armadio, 'AB')
        self.assertEqual(self.costume.luogo_custodia, 'Casa mia')

        field_names = [
            name
            for _title, opts in InventarioAdmin.fieldsets
            for name in opts['fields']
        ]
        self.assertIn('codice_armadio', field_names)
        self.assertIn('luogo_custodia', field_names)
        self.assertIn('codice_armadio', InventarioAdmin.list_display)
        self.assertIn('luogo_custodia', InventarioAdmin.list_display)

        form = InventarioAdminForm(
            data={
                'codice': '00720',
                'nome': 'Da admin',
                'descrizione': '',
                'categoria': 'santi',
                'stato_prestito': 'proprieta',
                'prestito_ente': '',
                'prestito_data_inizio': '',
                'prestito_data_fine': '',
                'prestito_indeterminato': False,
                'prestito_note': '',
                'codice_armadio': 'no!',
                'luogo_custodia': 'Sagrestia',
                'tags': [],
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn('codice_armadio', form.errors)

        form_ok = InventarioAdminForm(
            data={
                'codice': '00721',
                'nome': 'Da admin ok',
                'descrizione': '',
                'categoria': 'santi',
                'stato_prestito': 'proprieta',
                'prestito_ente': '',
                'prestito_data_inizio': '',
                'prestito_data_fine': '',
                'prestito_indeterminato': False,
                'prestito_note': '',
                'codice_armadio': 'c3',
                'luogo_custodia': '  Sagrestia  ',
                'tags': [],
            },
        )
        self.assertTrue(form_ok.is_valid(), form_ok.errors)
        saved = form_ok.save()
        self.assertEqual(saved.codice, '00721')
        self.assertEqual(saved.codice_armadio, 'C3')
        self.assertEqual(saved.luogo_custodia, 'Sagrestia')
