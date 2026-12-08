from django.urls import path

from .views import EcoPatchListView

urlpatterns = [
    path('ecopatches/', EcoPatchListView.as_view(), name='api_ecopatch_list'),
]
