""" Регистрация роутера """

from rest_framework.routers import DefaultRouter
from .views import OrderViewSet, PickupLocationViewSet

router = DefaultRouter()
router.register('pickup-locations', PickupLocationViewSet, basename='pickup-location')
router.register('', OrderViewSet, basename='order')

urlpatterns = router.urls