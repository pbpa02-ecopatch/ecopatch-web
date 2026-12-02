from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register('plants', views.PlantViewSet, basename='api_plant')

urlpatterns = router.urls
