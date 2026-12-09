"""Penanganan error global untuk seluruh REST API (`/api/...`).

Semua error API berbentuk JSON, tidak pernah halaman HTML:
- validasi:                400 `{"field": ["pesan"]}` (diatur view, tidak diubah di sini)
- tidak login / tidak berhak: 401 / 403 `{"detail": "..."}`
- terlalu banyak permintaan:  429 `{"detail": "...", "retry_after": detik}` + header `Retry-After`
- kesalahan tak terduga:    500 `{"detail": "Terjadi kesalahan di server..."}`, detailnya hanya masuk log
"""
import logging
import math

from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger('ecopatch.api')


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)

    if response is None:
        # Bukan error DRF (bug, database mati, dst.): jangan bocorkan isinya ke klien.
        view = context.get('view')
        request = context.get('request')
        logger.exception(
            'Kesalahan tak terduga di %s %s (%s)',
            getattr(request, 'method', '?'),
            getattr(request, 'path', '?'),
            view.__class__.__name__ if view else '?',
        )
        return Response(
            {'detail': 'Terjadi kesalahan di server. Coba lagi sebentar lagi.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, Throttled):
        wait = math.ceil(exc.wait) if exc.wait else None
        response.data = {'detail': 'Terlalu banyak permintaan. Coba lagi beberapa saat lagi.'}
        if wait:
            response.data['retry_after'] = wait
            response['Retry-After'] = str(wait)

    return response
