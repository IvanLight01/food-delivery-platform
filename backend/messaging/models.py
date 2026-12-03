from django.db import models
from django.conf import settings
from .storage import get_private_storage


class OrderMessage(models.Model):
    """Сообщение в чате конкретного заказа."""

    # Один заказ может содержать множество сообщений
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.PROTECT,
        related_name='messages',
        verbose_name='Заказ'
    )

    # Пользователь, который отправил сообщение
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='sent_order_messages',
        verbose_name='Отправитель'
    )

    # Текст необязателен: можно отправить только фото
    text = models.TextField(
        max_length=2000,
        blank=True,
        default='',
        verbose_name='Текст сообщения'
    )

    # Фотография необязательна
    # Фотографии сохраняются в закрытом хранилище
    image = models.ImageField(
        upload_to='order_messages/%Y/%m/',
        storage=get_private_storage,
        blank=True,
        verbose_name='Фотография'
    )

    # Время отправки устанавливается автоматически
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата отправки'
    )

    class Meta:
        verbose_name = 'Сообщение заказа'
        verbose_name_plural = 'Сообщения заказов'

        # От старых сообщений к новым
        # ID обеспечивает стабильный порядок
        ordering = ['created_at', 'id']

        indexes = [
            # Ускоряем получение переписки
            # конкретного заказа в порядке отправки
            models.Index(
                fields=['order', 'created_at']
            ),
        ]

        constraints = [
            # Запрещаем полностью пустые сообщения
            # Символ ~ означает логическое отрицание, а | — логическое «ИЛИ»
            models.CheckConstraint(
                condition=(
                    ~models.Q(text='')
                    | ~models.Q(image='')
                ),
                name='order_message_not_empty'
            ),
        ]

    def __str__(self):
        return (
            f'Заказ №{self.order_id} — '
            f'{self.sender.username}'
        )
