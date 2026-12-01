from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from seed_exchange.models import SeedExchange

from .serializers import SeedExchangeSerializer

IMAGE_TYPES = {'image/jpeg', 'image/png', 'image/webp'}
IMAGE_MAX_BYTES = 5 * 1024 * 1024


def validate_image(upload):
    """Foto divalidasi di server, bukan hanya di aplikasi."""
    if upload is None:
        return
    if upload.size > IMAGE_MAX_BYTES:
        raise ValueError('Ukuran foto maksimal 5 MB.')
    if upload.content_type not in IMAGE_TYPES:
        raise ValueError('Format foto harus JPG, PNG, atau WebP.')


class IsOwnerOrReadOnly(permissions.IsAuthenticatedOrReadOnly):
    """Baca publik, menulis harus login; mengubah hanya pemilik objek."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.user_id == request.user.id


class SeedExchangeViewSet(viewsets.ModelViewSet):
    """Listing Seed Exchange (`/api/seeds/`).

    - `GET /api/seeds/`: daftar listing dengan filter `search`, `item_type`,
      `plant`, `city`, `transaction_type`, `status`, dan `mine=true`.
    - `GET /api/seeds/<id>/`: detail listing.
    - `POST /api/seeds/`: buat listing (login).
    - `PATCH /api/seeds/<id>/`: ubah listing milik sendiri.
    - `DELETE /api/seeds/<id>/`: hapus listing milik sendiri.
    - `POST /api/seeds/<id>/book/`: ajukan booking.
    - `POST /api/seeds/<id>/accept/`: pemilik menerima booking.
    - `POST /api/seeds/<id>/complete/`: pemilik menandai selesai.
    - `POST /api/seeds/<id>/reopen/`: pemilik membuka kembali listing.
    - `POST /api/seeds/<id>/cancel/`: pemesan membatalkan booking.
    """

    serializer_class = SeedExchangeSerializer
    permission_classes = [IsOwnerOrReadOnly]

    def get_queryset(self):
        listings = SeedExchange.objects.select_related('user', 'reserved_by')
        if self.action != 'list':
            return listings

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
            if not self.request.user.is_authenticated:
                return listings.none()
            listings = listings.filter(user=self.request.user)
        if params.get('search'):
            query = params['search']
            listings = listings.filter(
                Q(title__icontains=query)
                | Q(plant_name__icontains=query)
                | Q(description__icontains=query)
            )
        return listings

    def create(self, request, *args, **kwargs):
        try:
            validate_image(request.FILES.get('image'))
        except ValueError as exc:
            return Response({'image': [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        try:
            validate_image(request.FILES.get('image'))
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
            return Response(
                {'detail': 'Tidak bisa memesan listing sendiri.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        claimed = SeedExchange.objects.filter(
            pk=listing.pk, status=SeedExchange.Status.AVAILABLE
        ).update(
            status=SeedExchange.Status.REQUESTED,
            reserved_by=request.user,
            updated_at=timezone.now(),
        )
        if not claimed:
            return Response(
                {'detail': 'Listing sudah tidak available.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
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
            return Response(
                {'detail': 'Listing ini tidak lagi menunggu konfirmasi.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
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
        reopened = (
            SeedExchange.objects.filter(pk=listing.pk)
            .exclude(status=SeedExchange.Status.AVAILABLE)
            .update(
                status=SeedExchange.Status.AVAILABLE,
                reserved_by=None,
                updated_at=timezone.now(),
            )
        )
        if not reopened:
            return Response(
                {'detail': 'Listing sudah available.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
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
        ).update(
            status=SeedExchange.Status.AVAILABLE,
            reserved_by=None,
            updated_at=timezone.now(),
        )
        if not cancelled:
            return Response(
                {'detail': 'Booking ini tidak bisa dibatalkan.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing.refresh_from_db()
        return Response(self.get_serializer(listing).data)
