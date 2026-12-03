from django.urls import path

from .views import (
    OrderMessageListCreateView,
    OrderMessageImageView,
)


urlpatterns = [
    # Получение и отправка сообщений
    path(
        'orders/<int:order_id>/messages/',
        OrderMessageListCreateView.as_view(),
        name='order-message-list-create'
    ),

    # Защищённое получение фотографии
    path(
        'messaging/<int:message_id>/image/',
        OrderMessageImageView.as_view(),
        name='order-message-image'
    ),
]