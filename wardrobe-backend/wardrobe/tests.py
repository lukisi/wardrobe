import os
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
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
from .models import Inventario, Lista


def _png_bytes(width: int, height: int, color=(10, 20, 30)) -> bytes:
    img = Image.new('RGB', (width, height), color)
    buf = BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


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
        self.user = User.objects.create_user(username='foto', password='foto-pass')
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
        self.costume.refresh_from_db()
        self.assertEqual(self.costume.immagine_content_type, 'image/jpeg')
        with Image.open(BytesIO(bytes(self.costume.immagine))) as img:
            self.assertEqual(max(img.size), IMMAGINE_MAX_EDGE)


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
