from rest_framework import serializers
from django.urls import reverse
from uuid import uuid4
from .models import OrderMessage


class OrderMessageSerializer(serializers.ModelSerializer):
    """Сериализатор сообщений между покупателем и поваром."""

    # Получаем имя отправителя из связанной модели User
    sender_name = serializers.CharField(
        source='sender.username',
        read_only=True
    )

    # Получаем роль отправителя
    sender_role = serializers.CharField(
        source='sender.role',
        read_only=True
    )

    # Фотографию принимаем при создании сообщения,
    # но не возвращаем прямой путь к файлу
    image = serializers.ImageField(
        required=False,
        write_only=True
    )

    # Формируем защищённую ссылку на фотографию
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = OrderMessage

        fields = (
            'id',
            'order',
            'sender',
            'sender_name',
            'sender_role',
            'text',
            'image',
            'image_url',
            'created_at',
        )

        # Покупатель не может самостоятельно
        # назначить отправителя или время сообщения
        read_only_fields = (
            'id',
            'order',
            'sender',
            'created_at',
        )

    def get_image_url(self, obj):
        """Возвращаем адрес защищённого API фотографии."""

        # Если фотографии нет, возвращаем null
        if not obj.image:
            return None

        return reverse(
            'order-message-image',
            kwargs={'message_id': obj.id}
        )

    def validate_image(self, image):
        """Проверяем размер и формат фотографии."""

        # Максимальный размер — 5 МБ
        max_size = 5 * 1024 * 1024

        if image.size > max_size:
            raise serializers.ValidationError(
                'Размер фотографии не должен превышать 5 МБ.'
            )

        # Разрешаем только распространённые форматы.
        # ImageField уже проверил содержимое через Pillow.
        allowed_formats = ('JPEG', 'PNG', 'WEBP')

        if image.image.format not in allowed_formats:
            raise serializers.ValidationError(
                'Допустимые форматы: JPEG, PNG и WEBP.'
            )

        # Ограничиваем разрешение изображения
        if image.image.width * image.image.height > 20_000_000:
            raise serializers.ValidationError(
                'Слишком большое разрешение фотографии.'
            )

        # Используем расширение реального формата изображения
        extensions = {
            'JPEG': 'jpg',
            'PNG': 'png',
            'WEBP': 'webp',
        }

        extension = extensions[image.image.format]

        # Генерируем уникальное имя файла
        # uuid4() генерирует случайный уникальный идентификатор
        image.name = f'{uuid4().hex}.{extension}'

        return image

    def validate(self, attrs):
        """Запрещаем отправку пустых сообщений."""

        # Удаляем пробелы в начале и конце текста
        text = attrs.get('text', '').strip()

        image = attrs.get('image')

        # Должен присутствовать текст или фотография
        if not text and not image:
            raise serializers.ValidationError(
                'Введите сообщение или прикрепите фотографию.'
            )

        # Сохраняем очищенный текст
        attrs['text'] = text

        return attrs