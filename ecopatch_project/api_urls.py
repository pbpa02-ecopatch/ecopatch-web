"""Daftar route REST API (`/api/...`) untuk aplikasi mobile.

Tiap PIC menambahkan satu baris `include()` untuk app-nya, dan route-nya didefinisikan di `<app>/api/urls.py`.
Pola URL, format respons, dan autentikasi mengikuti ARCHITECTURE.md di repo Flutter (§3 dan §5).
"""
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

# Dokumentasi terbuka untuk dibaca siapa pun (tanpa token); yang diberi token tetap hanya lewat endpoint API-nya.
_open = {'permission_classes': [AllowAny], 'authentication_classes': []}

urlpatterns = [
    path('schema/', SpectacularAPIView.as_view(**_open), name='api_schema'),  # OpenAPI 3 (YAML)
    path('docs/', SpectacularSwaggerView.as_view(url_name='api_schema', **_open), name='api_docs'),  # Swagger UI
    path('redoc/', SpectacularRedocView.as_view(url_name='api_schema', **_open), name='api_redoc'),  # Redoc
    path('auth/', include('main.api.urls')),
    path('', include('garden_journal.api.urls')),
    path('', include('plant_library.api.urls')),
    path('', include('seed_exchange.api.urls')),
    path('', include('smart_care.api.urls')),
    path('', include('my_ecopatch.api.urls')),
]
