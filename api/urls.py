"""URL API mobile EcoPatch.

Semua endpoint berada di bawah ``/api/`` dan mengikuti daftar di
ARCHITECTURE.md repo mobile.
"""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register('plants', views.PlantViewSet, basename='plant')
router.register('ecopatches', views.EcoPatchViewSet, basename='ecopatch')
router.register('patch-plants', views.PatchPlantViewSet, basename='patch-plant')
router.register('care-tasks', views.CareTaskViewSet, basename='care-task')
router.register('journals', views.GardenJournalViewSet, basename='journal')
router.register('seeds', views.SeedExchangeViewSet, basename='seed')

urlpatterns = [
    path('auth/register/', views.RegisterView.as_view(), name='api-register'),
    path('auth/login/', views.LoginView.as_view(), name='api-login'),
    path('auth/logout/', views.LogoutView.as_view(), name='api-logout'),
    path('auth/me/', views.MeView.as_view(), name='api-me'),
    path('weather/', views.WeatherView.as_view(), name='api-weather'),
    path('', include(router.urls)),
]
