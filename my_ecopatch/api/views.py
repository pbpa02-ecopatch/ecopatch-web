from functools import cached_property

from django.shortcuts import get_object_or_404
from rest_framework.generics import DestroyAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView, UpdateAPIView
from rest_framework.permissions import IsAuthenticated

from my_ecopatch.models import EcoPatch, PatchPlant

from .serializers import EcoPatchSerializer, PatchPlantSerializer, PatchPlantStatusSerializer


class OwnedPatchMixin:
    permission_classes = [IsAuthenticated]
    serializer_class = EcoPatchSerializer

    def get_queryset(self):
        return EcoPatch.objects.filter(owner=self.request.user).order_by('-created_at', '-pk')

    def profile_city(self):
        profile = getattr(self.request.user, 'profile', None)
        return profile.city if profile else ''


class EcoPatchListView(OwnedPatchMixin, ListCreateAPIView):
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, city=self.profile_city())


class EcoPatchDetailView(OwnedPatchMixin, RetrieveUpdateDestroyAPIView):
    def perform_update(self, serializer):
        serializer.save(city=self.profile_city() or serializer.instance.city)


class PatchPlantListView(ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = PatchPlantSerializer

    @cached_property
    def patch(self):
        return get_object_or_404(EcoPatch, pk=self.kwargs['pk'], owner=self.request.user)

    def get_queryset(self):
        return self.patch.plants.select_related('plant').order_by('pk')

    def create(self, request, *args, **kwargs):
        # Periksa kepemilikan sebelum memproses data tanaman.
        self.patch
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(patch=self.patch)


class PatchPlantDetailView(UpdateAPIView, DestroyAPIView):
    http_method_names = ['patch', 'delete', 'options']
    permission_classes = [IsAuthenticated]
    serializer_class = PatchPlantStatusSerializer

    def get_queryset(self):
        return PatchPlant.objects.filter(patch__owner=self.request.user)
