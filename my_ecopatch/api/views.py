from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated

from my_ecopatch.models import EcoPatch

from .serializers import EcoPatchSummarySerializer


class EcoPatchListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = EcoPatchSummarySerializer

    def get_queryset(self):
        return EcoPatch.objects.filter(owner=self.request.user).order_by('-created_at', '-pk')
