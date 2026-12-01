from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register('seeds', views.SeedExchangeViewSet, basename='api_seed')

urlpatterns = router.urls
