"""Endpoint Django REST Framework untuk aplikasi mobile EcoPatch.

Semua aturan yang sudah ada di web dipakai ulang di sini: query difilter
``request.user``, status listing memakai conditional UPDATE, cuaca tetap
diambil lewat Smart Care. Tidak ada data statis di sisi aplikasi.
"""

from django.contrib.auth import authenticate
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from garden_journal.models import GardenJournal
from main.models import Profile
from my_ecopatch.models import EcoPatch, PatchPlant
from plant_library.models import Plant
from plant_library.views import matching_plants
from seed_exchange.models import SeedExchange
from smart_care.models import CareTask
from smart_care.weather import DEFAULT_CITY, WeatherUnavailable, weather_payload

from .serializers import (
    CareTaskSerializer,
    EcoPatchSerializer,
    GardenJournalSerializer,
    LoginSerializer,
    PatchPlantSerializer,
    PlantSerializer,
    ProfileSerializer,
    RegisterSerializer,
    SeedExchangeSerializer,
    UserSerializer,
)

IMAGE_TYPES = {'image/jpeg', 'image/png', 'image/webp'}
IMAGE_MAX_BYTES = 5 * 1024 * 1024


def _validate_image(upload):
    """Foto yang diunggah lewat API divalidasi di server, bukan hanya di aplikasi."""
    if upload is None:
        return
    if upload.size > IMAGE_MAX_BYTES:
        raise ValueError('Ukuran foto maksimal 5 MB.')
    if upload.content_type not in IMAGE_TYPES:
        raise ValueError('Format foto harus JPG, PNG, atau WebP.')


def _profile_city(user):
    """Kota hanya diisi di Profil; EcoPatch menyimpan salinannya."""
    profile = getattr(user, 'profile', None)
    return profile.city if profile else ''


class IsAdminOrReadOnly(IsAuthenticatedOrReadOnly):
    """Katalog tanaman boleh dibaca siapa saja, diubah hanya admin."""

    def has_permission(self, request, view):
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return True
        return bool(request.user and request.user.is_staff)


class IsOwnerOrReadOnly(IsAuthenticatedOrReadOnly):
    """Baca publik, menulis harus login; mengubah hanya pemilik objek."""

    def has_object_permission(self, request, view, obj):
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return True
        return obj.user_id == request.user.id


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        Profile.objects.get_or_create(user=user)
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {'token': token.key, 'user': UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data['username'],
            password=serializer.validated_data['password'],
        )
        if user is None:
            return Response(
                {'detail': 'Username atau password salah.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        token, _ = Token.objects.get_or_create(user=user)
        return Response({'token': token.key, 'user': UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        user = request.user
        for field in ('first_name', 'last_name', 'email'):
            if field in request.data:
                setattr(user, field, request.data[field])
        user.save(update_fields=['first_name', 'last_name', 'email'])

        profile, _ = Profile.objects.get_or_create(user=user)
        serializer = ProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(user).data)


class PlantViewSet(viewsets.ModelViewSet):
    serializer_class = PlantSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        plants = Plant.objects.all()
        params = self.request.query_params
        if params.get('search'):
            plants = plants.filter(
                Q(name__icontains=params['search']) | Q(scientific_name__icontains=params['search'])
            )
        if params.get('category'):
            plants = plants.filter(category=params['category'])
        if params.get('sunlight'):
            plants = plants.filter(sunlight=params['sunlight'])
        if params.get('difficulty'):
            plants = plants.filter(difficulty=params['difficulty'])
        if params.get('indoor_outdoor'):
            plants = plants.filter(indoor_outdoor=params['indoor_outdoor'])
        if params.get('space'):
            plants = plants.filter(space_requirement=params['space'])
        return plants

    @action(detail=False, methods=['get'], permission_classes=[IsAuthenticated])
    def recommendations(self, request):
        """Tanaman yang cocok untuk satu EcoPatch milik pengguna."""
        patch_id = request.query_params.get('patch')
        if not patch_id:
            return Response({'detail': 'Parameter patch wajib diisi.'}, status=status.HTTP_400_BAD_REQUEST)
        patch = get_object_or_404(EcoPatch, pk=patch_id, owner=request.user)
        queryset = matching_plants(patch)
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


class EcoPatchViewSet(viewsets.ModelViewSet):
    serializer_class = EcoPatchSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return EcoPatch.objects.filter(owner=self.request.user).prefetch_related('plants__plant')

    def perform_create(self, serializer):
        serializer.save(
            owner=self.request.user,
            city=serializer.validated_data.get('city') or _profile_city(self.request.user),
        )

    def perform_update(self, serializer):
        serializer.save(city=serializer.validated_data.get('city') or _profile_city(self.request.user))

    @action(detail=True, methods=['post'], url_path='plants')
    def add_plant(self, request, pk=None):
        """Tambah tanaman dari Plant Library ke EcoPatch ini."""
        patch = self.get_object()
        serializer = PatchPlantSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        serializer.save(patch=patch)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PatchPlantViewSet(
    viewsets.GenericViewSet,
    viewsets.mixins.UpdateModelMixin,
    viewsets.mixins.DestroyModelMixin,
):
    """Ubah status/jumlah/tanggal atau hapus tanaman dari EcoPatch."""

    serializer_class = PatchPlantSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return PatchPlant.objects.filter(patch__owner=self.request.user).select_related('plant', 'patch')


class CareTaskViewSet(viewsets.ModelViewSet):
    serializer_class = CareTaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        tasks = CareTask.objects.filter(user=self.request.user).select_related('patch_plant')
        params = self.request.query_params
        if params.get('date'):
            tasks = tasks.filter(due_date=params['date'])
        if params.get('completed') in ('true', 'false'):
            done = params['completed'] == 'true'
            tasks = tasks.filter(status=CareTask.Status.COMPLETED) if done else tasks.exclude(
                status=CareTask.Status.COMPLETED,
            )
        return tasks

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        task = self.get_object()
        task.set_status(CareTask.Status.COMPLETED)
        return Response(self.get_serializer(task).data)

    @action(detail=True, methods=['post'])
    def undo(self, request, pk=None):
        task = self.get_object()
        task.set_status(CareTask.Status.PENDING)
        return Response(self.get_serializer(task).data)


class WeatherView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        city = request.query_params.get('city') or _profile_city(request.user)
        if not city:
            city = EcoPatch.objects.filter(owner=request.user).values_list('city', flat=True).first() or DEFAULT_CITY
        try:
            payload = weather_payload(city)
        except WeatherUnavailable as exc:
            return Response({'detail': f'Cuaca sedang tidak tersedia: {exc}'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(payload)


class GardenJournalViewSet(viewsets.ModelViewSet):
    serializer_class = GardenJournalSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        journals = GardenJournal.objects.filter(user=self.request.user)
        params = self.request.query_params
        if params.get('plant_name'):
            journals = journals.filter(plant_name__icontains=params['plant_name'])
        if params.get('ecopatch'):
            journals = journals.filter(ecopatch_id=params['ecopatch'])
        if params.get('condition'):
            journals = journals.filter(plant_condition=params['condition'])
        if params.get('date_from'):
            journals = journals.filter(date__gte=params['date_from'])
        if params.get('date_to'):
            journals = journals.filter(date__lte=params['date_to'])
        if params.get('sort') == 'oldest':
            journals = journals.order_by('date', 'created_at')
        return journals

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def _check_image(self, request):
        try:
            _validate_image(request.FILES.get('image'))
        except ValueError as exc:
            return Response({'image': [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return None

    def create(self, request, *args, **kwargs):
        error = self._check_image(request)
        return error or super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        error = self._check_image(request)
        return error or super().update(request, *args, **kwargs)

    @action(detail=False, methods=['get'])
    def books(self, request):
        """Rak buku: satu item per tanaman, dengan jumlah catatan dan kondisi terakhir."""
        journals = self.get_queryset()
        books = []
        for plant_name in journals.exclude(plant_name='').values_list('plant_name', flat=True).distinct().order_by('plant_name'):
            entries = journals.filter(plant_name=plant_name)
            latest = entries.first()
            books.append({
                'plant_name': plant_name,
                'count': entries.count(),
                'latest_date': latest.date if latest else None,
                'latest_condition': latest.plant_condition if latest else '',
                'latest_condition_display': latest.get_plant_condition_display() if latest else '',
                'cover_pattern': (latest.cover_pattern if latest else '') or 'flowers',
                'cover_color': (latest.cover_color if latest else '') or '',
                'ecopatch_name': latest.ecopatch_name if latest else '',
            })
        return Response(books)

    @action(detail=True, methods=['post'])
    def photo(self, request, pk=None):
        """Unggah cepat foto jurnal (maks 5 MB, JPG/PNG/WebP)."""
        journal = self.get_object()
        upload = request.FILES.get('image')
        if upload is None:
            return Response({'image': ['Pilih foto terlebih dahulu.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            _validate_image(upload)
        except ValueError as exc:
            return Response({'image': [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        journal.image = upload
        journal.save(update_fields=['image', 'updated_at'])
        return Response(self.get_serializer(journal, context={'request': request}).data)


class SeedExchangeViewSet(viewsets.ModelViewSet):
    serializer_class = SeedExchangeSerializer
    permission_classes = [IsOwnerOrReadOnly]

    def get_queryset(self):
        listings = SeedExchange.objects.select_related('user', 'reserved_by')
        params = self.request.query_params
        if params.get('item_type'):
            listings = listings.filter(item_type=params['item_type'])
        if params.get('plant'):
            listings = listings.filter(plant_name__icontains=params['plant'])
        if params.get('city'):
            listings = listings.filter(city=params['city'])
        if params.get('transaction_type'):
            listings = listings.filter(transaction_type=params['transaction_type'])
        if params.get('status'):
            listings = listings.filter(status=params['status'])
        if params.get('mine') in ('true', '1'):
            listings = listings.filter(user=self.request.user)
        if params.get('search'):
            query = params['search']
            listings = listings.filter(
                Q(title__icontains=query) | Q(plant_name__icontains=query) | Q(description__icontains=query)
            )
        return listings

    def create(self, request, *args, **kwargs):
        try:
            _validate_image(request.FILES.get('image'))
        except ValueError as exc:
            return Response({'image': [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        try:
            _validate_image(request.FILES.get('image'))
        except ValueError as exc:
            return Response({'image': [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        profile = getattr(self.request.user, 'profile', None)
        contact = profile.contact_text() if profile else ''
        serializer.save(user=self.request.user, contact=contact)

    @action(detail=True, methods=['post'])
    def book(self, request, pk=None):
        """Booking oleh pengguna lain: available -> menunggu konfirmasi."""
        listing = get_object_or_404(SeedExchange, pk=pk)
        if listing.user_id == request.user.id:
            return Response({'detail': 'Tidak bisa memesan listing sendiri.'}, status=status.HTTP_403_FORBIDDEN)
        claimed = SeedExchange.objects.filter(pk=listing.pk, status=SeedExchange.Status.AVAILABLE).update(
            status=SeedExchange.Status.REQUESTED,
            reserved_by=request.user,
            updated_at=timezone.now(),
        )
        if not claimed:
            return Response({'detail': 'Listing sudah tidak available.'}, status=status.HTTP_400_BAD_REQUEST)
        listing.refresh_from_db()
        return Response(self.get_serializer(listing).data)

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        """Pemilik menerima booking: menunggu konfirmasi -> reserved."""
        listing = get_object_or_404(SeedExchange, pk=pk, user=request.user)
        accepted = SeedExchange.objects.filter(
            pk=listing.pk,
            status=SeedExchange.Status.REQUESTED,
            reserved_by__isnull=False,
        ).update(status=SeedExchange.Status.RESERVED, updated_at=timezone.now())
        if not accepted:
            return Response({'detail': 'Listing ini tidak lagi menunggu konfirmasi.'}, status=status.HTTP_400_BAD_REQUEST)
        listing.refresh_from_db()
        return Response(self.get_serializer(listing).data)

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        """Pemilik menandai selesai: reserved -> completed."""
        listing = get_object_or_404(SeedExchange, pk=pk, user=request.user)
        done = SeedExchange.objects.filter(
            pk=listing.pk,
            status=SeedExchange.Status.RESERVED,
        ).update(status=SeedExchange.Status.COMPLETED, updated_at=timezone.now())
        if not done:
            return Response(
                {'detail': 'Hanya listing yang sudah diterima yang bisa diselesaikan.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing.refresh_from_db()
        return Response(self.get_serializer(listing).data)

    @action(detail=True, methods=['post'])
    def reopen(self, request, pk=None):
        """Pemilik menolak booking atau membuka kembali listing."""
        listing = get_object_or_404(SeedExchange, pk=pk, user=request.user)
        reopened = SeedExchange.objects.filter(pk=listing.pk).exclude(
            status=SeedExchange.Status.AVAILABLE,
        ).update(status=SeedExchange.Status.AVAILABLE, reserved_by=None, updated_at=timezone.now())
        if not reopened:
            return Response({'detail': 'Listing sudah available.'}, status=status.HTTP_400_BAD_REQUEST)
        listing.refresh_from_db()
        return Response(self.get_serializer(listing).data)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Pemesan membatalkan booking selama masih menunggu konfirmasi."""
        listing = get_object_or_404(SeedExchange, pk=pk)
        cancelled = SeedExchange.objects.filter(
            pk=listing.pk,
            status=SeedExchange.Status.REQUESTED,
            reserved_by=request.user,
        ).update(status=SeedExchange.Status.AVAILABLE, reserved_by=None, updated_at=timezone.now())
        if not cancelled:
            return Response(
                {'detail': 'Booking ini tidak bisa dibatalkan.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing.refresh_from_db()
        return Response(self.get_serializer(listing).data)
