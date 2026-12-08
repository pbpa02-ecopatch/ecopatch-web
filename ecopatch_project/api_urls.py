"""Daftar route REST API (`/api/...`) untuk aplikasi mobile.

Tiap PIC menambahkan satu baris `include()` untuk app-nya, dan route-nya didefinisikan di `<app>/api/urls.py`.
Pola URL, format respons, dan autentikasi mengikuti ARCHITECTURE.md di repo Flutter (§3 dan §5).
"""
from django.urls import include, path

urlpatterns = [
    path('auth/', include('main.api.urls')),
    path('', include('garden_journal.api.urls')),
    path('', include('plant_library.api.urls')),
    path('', include('seed_exchange.api.urls')),
    path('', include('smart_care.api.urls')),
    path('', include('my_ecopatch.api.urls')),
]
