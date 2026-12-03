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
from .models import Inventario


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
