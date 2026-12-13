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
from rest_framework_simplejwt.tokens import RefreshToken

from .immagine import (
    IMMAGINE_MAX_EDGE,
    ImagePrepareError,
    prepare_costume_image,
)
from .models import Categoria, FotoCostume, Inventario, Lista, MovimentoPrestito, Tag, VoceLista
from .permissions import GESTISCE_COSTUMI_CODENAME, GESTORI_COSTUMI_GROUP


def _png_bytes(width: int, height: int, color=(10, 20, 30)) -> bytes:
    img = Image.new('RGB', (width, height), color)
    buf = BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def grant_gestore(user):
    """Add user to Gestori costumi (permission from migration 0011)."""
    group, _ = Group.objects.get_or_create(name=GESTORI_COSTUMI_GROUP)
    perm = Permission.objects.get(
        content_type__app_label='wardrobe',
        codename=GESTISCE_COSTUMI_CODENAME,
    )
    group.permissions.add(perm)
    user.groups.add(group)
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
        self.assertEqual(ok.json()['username'], 'gestore')

        self._auth(self.limited)
        limited = self.client.get(reverse('wardrobe:me'))
        self.assertEqual(limited.status_code, 200)
        self.assertFalse(limited.json()['can_manage_costumi'])

        self._auth(self.staff)
        staff = self.client.get(reverse('wardrobe:me'))
        self.assertTrue(staff.json()['can_manage_costumi'])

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
