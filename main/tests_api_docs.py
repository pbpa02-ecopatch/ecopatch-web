"""Dokumentasi REST API otomatis: skema OpenAPI, Swagger UI, dan Redoc."""
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient


class ApiDocsTests(TestCase):
    def test_openapi_schema_lists_the_api_without_a_token(self):
        response = APIClient().get(reverse('api_schema'))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn('openapi: 3', body)
        self.assertIn('/api/auth/login/', body)
        self.assertIn('/api/auth/google/', body)
        self.assertIn('/api/plants/', body)

    def test_swagger_and_redoc_pages_open_without_a_token(self):
        for name in ('api_docs', 'api_redoc'):
            with self.subTest(name):
                self.assertEqual(APIClient().get(reverse(name)).status_code, 200)
