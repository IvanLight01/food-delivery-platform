from django.urls import path
from .views import PromoCheckView


urlpatterns = [
    path('check/', PromoCheckView.as_view(), name='promo-check'),
]