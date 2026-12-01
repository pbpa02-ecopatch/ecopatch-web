from datetime import date

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from smart_care.models import CareTask
from smart_care.plant_source import patch_plant_name, is_outdoor, user_patch_plants
from smart_care.views import _current_city
from smart_care.weather import CITIES, WeatherUnavailable, weather_payload

from .serializers import CareTaskSerializer

Status = CareTask.Status


class CareTaskViewSet(viewsets.ModelViewSet):
    """CRUD tugas perawatan milik user yang login.

    Query tugas SELALU difilter `user=request.user`. Tugas milik orang lain menghasilkan 404, bukan 403, jadi
    keberadaannya tidak bocor. List mendukung `?date=YYYY-MM-DD` dan `?completed=true|false`; tugas yang dilewati
    (skipped) tidak ditampilkan, sama seperti di web.
    """

    serializer_class = CareTaskSerializer

    def get_queryset(self):
        queryset = CareTask.objects.filter(user=self.request.user).select_related('patch_plant__patch')
        if self.action != 'list':
            return queryset

        queryset = queryset.exclude(status=Status.SKIPPED)
        params = self.request.query_params

        day = params.get('date')
        if day:
            try:
                queryset = queryset.filter(due_date=date.fromisoformat(day))
            except ValueError:
                raise ValidationError({'date': 'Format tanggal harus YYYY-MM-DD.'})

        completed = params.get('completed')
        if completed is not None:
            if completed.lower() not in ('true', 'false'):
                raise ValidationError({'completed': 'Isi dengan true atau false.'})
            queryset = queryset.filter(status=Status.COMPLETED if completed.lower() == 'true' else Status.PENDING)
        return queryset

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        """Tandai selesai. Idempoten: memanggilnya dua kali tetap menghasilkan tugas selesai."""
        return self._set_status(Status.COMPLETED)

    @action(detail=True, methods=['post'])
    def undo(self, request, pk=None):
        """Batalkan selesai (kembali ke belum selesai)."""
        return self._set_status(Status.PENDING)

    def _set_status(self, new_status):
        task = self.get_object()  # 404 bila bukan milik user
        if task.status == Status.SKIPPED:
            return Response({'detail': 'Tugas ini sudah dilewati.'}, status=status.HTTP_409_CONFLICT)
        if task.status != new_status:
            task.set_status(new_status)
        return Response(self.get_serializer(task).data)

    @action(detail=False, methods=['get'])
    def plants(self, request):
        """Tanaman milik user yang bisa diberi tugas (dari My EcoPatch), untuk pilihan di form tambah/ubah."""
        rows = [
            {
                'id': plant.pk,
                'name': patch_plant_name(plant),
                'place': plant.patch.name,
                'is_outdoor': is_outdoor(plant),
            }
            for plant in user_patch_plants(request.user)
        ]
        return Response([row for row in rows if row['name']])


class WeatherView(APIView):
    """Cuaca 7 hari + saran perawatan untuk kota user, lewat logika `smart_care/weather.py`.

    Flutter tidak memanggil Open-Meteo langsung. Kota dari profil user; `?city=` hanya diterima bila kota itu ada di
    daftar yang didukung (koordinat selalu berasal dari data internal, tidak pernah dari input). Bila Open-Meteo
    gagal, balasannya 503 `{"available": false}` dan app tetap menampilkan daftar tugas tanpa kartu cuaca.
    """

    def get(self, request):
        requested = request.query_params.get('city', '').strip()
        city = requested if requested in CITIES else _current_city(request.user)
        try:
            return Response(weather_payload(city))
        except WeatherUnavailable:
            return Response(
                {'available': False, 'city': city, 'message': 'Cuaca belum bisa dimuat.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
