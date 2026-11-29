from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

# Dipasang di /api/ lewat ecopatch_project/api_urls.py. Daftar endpoint ada di ARCHITECTURE.md (repo Flutter) §4.4.
router = SimpleRouter()
router.register('care-tasks', views.CareTaskViewSet, basename='api_care_task')

urlpatterns = [
    # GET: cuaca + saran untuk kota user (JSON, 503 bila Open-Meteo gagal)
    path('weather/', views.WeatherView.as_view(), name='api_weather'),
    *router.urls,
]
