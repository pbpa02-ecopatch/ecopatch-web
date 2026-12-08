from django.urls import path

from .views import EcoPatchDetailView, EcoPatchListView, PatchPlantDetailView, PatchPlantListView

urlpatterns = [
    path('ecopatches/', EcoPatchListView.as_view(), name='api_ecopatch_list'),
    path('ecopatches/<int:pk>/', EcoPatchDetailView.as_view(), name='api_ecopatch_detail'),
    path('ecopatches/<int:pk>/plants/', PatchPlantListView.as_view(), name='api_patch_plant_list'),
    path('patch-plants/<int:pk>/', PatchPlantDetailView.as_view(), name='api_patch_plant_detail'),
]
