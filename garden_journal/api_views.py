from rest_framework import generics, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import GardenJournal
from .serializers import GardenJournalSerializer


class GardenJournalListCreateAPIView(generics.ListCreateAPIView):
    """
    GET  /api/journals/       -> List semua jurnal milik user yang login.
    POST /api/journals/       -> Tambah catatan jurnal baru untuk user yang login.
    """
    serializer_class = GardenJournalSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = GardenJournal.objects.filter(user=self.request.user)

        plant_name = self.request.query_params.get("plant_name")
        if plant_name:
            qs = qs.filter(plant_name__iexact=plant_name)

        ecopatch_name = self.request.query_params.get("ecopatch_name")
        if ecopatch_name:
            qs = qs.filter(ecopatch_name__iexact=ecopatch_name)

        condition = self.request.query_params.get("condition")
        if condition:
            qs = qs.filter(plant_condition=condition)

        sort_by = self.request.query_params.get("sort", "newest")
        if sort_by == "oldest":
            qs = qs.order_by("date", "created_at")
        elif sort_by == "a_z":
            qs = qs.order_by("plant_name", "-date", "-created_at")
        elif sort_by == "z_a":
            qs = qs.order_by("-plant_name", "-date", "-created_at")
        else:
            qs = qs.order_by("-date", "-created_at")

        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class GardenJournalDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/journals/<int:pk>/ -> Detail catatan jurnal.
    PUT    /api/journals/<int:pk>/ -> Update penuh catatan jurnal.
    PATCH  /api/journals/<int:pk>/ -> Update sebagian catatan jurnal.
    DELETE /api/journals/<int:pk>/ -> Hapus catatan jurnal.
    """
    serializer_class = GardenJournalSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return GardenJournal.objects.filter(user=self.request.user)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def garden_journal_plant_books_api(request):
    """
    GET /api/journals/books/
    Mengembalikan daftar ringkasan buku per tanaman untuk tampilan shelf di Flutter.
    """
    journals = GardenJournal.objects.filter(user=request.user)

    plants_data = []
    book_pairs = (
        journals.order_by()
        .values_list("plant_name", "ecopatch_name")
        .distinct()
    )
    seen_book_keys = set()

    for p_name, ep_name in book_pairs:
        clean_name = (p_name or "").strip()
        clean_patch = (ep_name or "").strip()
        if not clean_name:
            continue
        book_key = (clean_name.lower(), clean_patch.lower())
        if book_key in seen_book_keys:
            continue
        seen_book_keys.add(book_key)
        p_entries = journals.filter(
            plant_name__iexact=clean_name,
            ecopatch_name__iexact=clean_patch,
        ).order_by("-date", "-created_at")
        latest = p_entries.first()
        total_entries = p_entries.count()
        image_url = None
        if latest and latest.image:
            image_url = request.build_absolute_uri(latest.image.url)

        plants_data.append({
            "plant_name": p_name,
            "total_entries": total_entries,
            "latest_condition": latest.plant_condition if latest else "healthy",
            "latest_condition_display": latest.get_plant_condition_display() if latest else "Healthy",
            "latest_date": str(latest.date) if latest else None,
            "latest_height": latest.plant_height if latest else None,
            "ecopatch_name": latest.ecopatch_name if latest else "",
            "cover_pattern": latest.cover_pattern if latest else "flowers",
            "cover_color": latest.cover_color if latest else "",
            "image_url": image_url,
        })

    sort_by = request.query_params.get("sort", "newest")
    if sort_by == "oldest":
        plants_data.sort(key=lambda b: (b["latest_date"] or "", b["plant_name"].lower()))
    elif sort_by == "a_z":
        plants_data.sort(key=lambda b: b["plant_name"].lower())
    elif sort_by == "z_a":
        plants_data.sort(key=lambda b: b["plant_name"].lower(), reverse=True)
    else:
        plants_data.sort(key=lambda b: (b["latest_date"] or "", b["plant_name"].lower()), reverse=True)

    from my_ecopatch.models import EcoPatch, PatchPlant

    ecopatch_names = list(
        EcoPatch.objects.filter(owner=request.user)
        .order_by("name")
        .values_list("name", flat=True)
    )
    has_ecopatch = len(ecopatch_names) > 0
    patch_plants = (
        PatchPlant.objects.filter(patch__owner=request.user)
        .exclude(status=PatchPlant.Status.REMOVED)
        .select_related("plant", "patch")
        .order_by("patch__name", "id")
    )
    user_plants = []
    seen_plants = set()
    has_planned_plants = False
    for pp in patch_plants:
        p_name = (pp.plant.name if pp.plant_id else pp.plant_name).strip()
        if not p_name:
            continue
        if pp.status == PatchPlant.Status.PLANNED:
            has_planned_plants = True
        key = (p_name.lower(), pp.patch_id)
        if key in seen_plants:
            continue
        seen_plants.add(key)
        user_plants.append({
            "plant_name": p_name,
            "ecopatch_id": pp.patch_id,
            "ecopatch_name": pp.patch.name,
            "status": pp.status,
        })

    return Response({
        "status": "success",
        "total_books": len(plants_data),
        "books": plants_data,
        "has_ecopatch": has_ecopatch,
        "ecopatch_names": ecopatch_names,
        "has_user_plants": len(user_plants) > 0,
        "has_planned_plants": has_planned_plants,
        "user_plants": user_plants,
    })
