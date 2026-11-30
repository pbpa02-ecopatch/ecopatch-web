from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from my_ecopatch.models import EcoPatch
from plant_library.models import Plant
from plant_library.views import fit_hint, matching_plants, parse_query_keywords

from .serializers import PlantSerializer


class IsAdminOrReadOnly(permissions.BasePermission):
    """Baca publik untuk semua orang; ubah/hapus hanya untuk admin (`is_staff`)."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class PlantViewSet(viewsets.ModelViewSet):
    """Katalog Plant Library (`/api/plants/`).

    - `GET /api/plants/`: daftar dengan filter `search` / `q`, `category`,
      `sunlight`, `difficulty`, `indoor_outdoor`, `space_requirement` (alias
      `space`), dan `watering`.
    - `GET /api/plants/<id>/`: detail tanaman.
    - `GET /api/plants/recommendations/?patch=<id>`: rekomendasi untuk EcoPatch
      milik `request.user` (memakai `matching_plants` & `fit_hint` dari web).
    - `POST / PATCH / PUT / DELETE`: khusus admin (`is_staff`).
    """

    serializer_class = PlantSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = Plant.objects.all()
        if self.action != 'list':
            return queryset

        params = self.request.query_params
        raw_query = (params.get('search') or params.get('q') or '').strip()
        category = params.get('category', '').strip()
        sunlight = params.get('sunlight', '').strip()
        difficulty = params.get('difficulty', '').strip()
        indoor_outdoor = params.get('indoor_outdoor', '').strip()
        space_requirement = (
            params.get('space_requirement') or params.get('space') or ''
        ).strip()
        watering = params.get('watering', '').strip()

        if raw_query:
            kw_filters, remaining_text = parse_query_keywords(raw_query)
            sunlight = sunlight or kw_filters.get('sunlight', '')
            difficulty = difficulty or kw_filters.get('difficulty', '')
            indoor_outdoor = indoor_outdoor or kw_filters.get('indoor_outdoor', '')
            watering = watering or kw_filters.get('watering', '')
            if remaining_text:
                queryset = queryset.filter(
                    Q(name__icontains=remaining_text)
                    | Q(scientific_name__icontains=remaining_text)
                )

        if category:
            queryset = queryset.filter(category=category)
        if sunlight:
            queryset = queryset.filter(sunlight=sunlight)
        if difficulty:
            queryset = queryset.filter(difficulty=difficulty)
        if indoor_outdoor:
            queryset = queryset.filter(indoor_outdoor=indoor_outdoor)
        if space_requirement:
            queryset = queryset.filter(space_requirement=space_requirement)
        if watering:
            queryset = queryset.filter(watering=watering)

        return queryset

    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def recommendations(self, request):
        """Rekomendasi tanaman berdasarkan kondisi satu EcoPatch milik user."""
        patch_id = request.query_params.get('patch', '').strip()
        if not patch_id:
            raise ValidationError({'patch': 'Parameter patch wajib diisi.'})
        if not patch_id.isdigit():
            raise ValidationError({'patch': 'Id EcoPatch harus berupa angka.'})

        patch = get_object_or_404(EcoPatch, pk=int(patch_id), owner=request.user)
        plants = matching_plants(patch)
        serializer = self.get_serializer(plants, many=True)
        payload = []
        for plant, data in zip(plants, serializer.data):
            _, reason = fit_hint(plant, patch)
            payload.append({**data, 'reason': reason})
        return Response(payload)
