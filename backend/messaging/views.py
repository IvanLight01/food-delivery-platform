from django.shortcuts import get_object_or_404
from django.http import FileResponse
from django.utils.cache import patch_cache_control

from rest_framework import generics
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import (
    JSONParser,
    MultiPartParser,
    FormParser,
)

from orders.models import Order

from .models import OrderMessage
from .serializers import OrderMessageSerializer
from .permissions import (
    can_access_order_chat,
    can_send_order_message,
)


# ListCreateAPIView	объединяет получение списка и создание объектов
class OrderMessageListCreateView(generics.ListCreateAPIView):
    """Получение переписки и отправка сообщений."""

    serializer_class = OrderMessageSerializer
    permission_classes = [IsAuthenticated]

    # JSON — для текста, multipart — для фотографий
    parser_classes = [
        JSONParser,
        MultiPartParser,
        FormParser,
    ]

    # Пока возвращаем всю переписку конкретного заказа
    pagination_class = None

    def get_order(self):
        """Получаем заказ и проверяем права доступа."""

        order = get_object_or_404(
            Order,
            pk=self.kwargs['order_id']
        )

        # Запрещаем просмотр чужой переписки
        # PermissionDenied	возвращает ошибку 403
        if not can_access_order_chat(self.request.user, order):
            raise PermissionDenied(
                'У вас нет доступа к этому чату.'
            )

        return order

    def get_queryset(self):
        """Получаем сообщения конкретного заказа."""

        # Swagger может вызывать метод при генерации схемы
        if getattr(self, 'swagger_fake_view', False):
            return OrderMessage.objects.none()

        order = self.get_order()

        return (
            OrderMessage.objects
            .filter(order=order)
            .select_related('sender')
            .order_by('created_at', 'id')
        )

    def create(self, request, *args, **kwargs):
        """Проверяем права до обработки сообщения."""

        order = self.get_order()

        if not can_send_order_message(request.user, order):
            raise PermissionDenied(
                'Вы не можете отправлять сообщения в этот чат.'
            )

        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        """Сохраняем сообщение от текущего пользователя."""

        serializer.save(
            order=self.get_order(),
            sender=self.request.user
        )


class OrderMessageImageView(APIView):
    """Защищённое получение фотографии сообщения."""

    permission_classes = [IsAuthenticated]

    def get(self, request, message_id):
        # Находим сообщение вместе со связанным заказом
        message = get_object_or_404(
            OrderMessage.objects.select_related('order'),
            pk=message_id
        )

        # Проверяем право просмотра переписки
        if not can_access_order_chat(request.user, message.order):
            raise PermissionDenied(
                'У вас нет доступа к этой фотографии.'
            )

        # Проверяем наличие фотографии
        if not message.image:
            from django.http import Http404
            raise Http404('Фотография отсутствует.')

        try:
            # Открываем файл через файловое хранилище Django
            # 'rb' открывает файл для чтения в двоичном формате
            image_file = message.image.open('rb')

        except FileNotFoundError:
            from django.http import Http404
            raise Http404('Фотография не найдена.')

        # Передаём файл пользователю
        response = FileResponse(
            image_file,
            as_attachment=False
        )

        # Запрещаем кэширование личных фотографий
        patch_cache_control(
            response,
            private=True,
            no_store=True
        )

        response['X-Content-Type-Options'] = 'nosniff'

        return response
