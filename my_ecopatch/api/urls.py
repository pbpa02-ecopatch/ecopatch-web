from django.urls import path

from .views import EcoPatchDetailView, EcoPatchListView

urlpatterns = [
    path('ecopatches/', EcoPatchListView.as_view(), name='api_ecopatch_list'),
    path('ecopatches/<int:pk>/', EcoPatchDetailView.as_view(), name='api_ecopatch_detail'),
]
