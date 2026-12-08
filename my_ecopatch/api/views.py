from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.permissions import IsAuthenticated

from my_ecopatch.models import EcoPatch

from .serializers import EcoPatchSerializer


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
