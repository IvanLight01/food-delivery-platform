from django.conf import settings
from django.db import models
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator
)


class Review(models.Model):

    # Автор отзыва
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='reviews',
        verbose_name='Покупатель'
    )

    # Блюдо, на которое оставлен отзыв
    product = models.ForeignKey(
        'menu.Product',
        on_delete=models.PROTECT,
        related_name='reviews',
        verbose_name='Блюдо'
    )

    # Оценка от 1 до 5
    rating = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(5)
        ],
        verbose_name='Оценка'
    )

    # Необязательный текст отзыва
    comment = models.TextField(
        blank=True,
        verbose_name='Комментарий'
    )

    # Видимость отзыва
    is_active = models.BooleanField(
        default=True,
        verbose_name='Активен'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата создания'
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Дата изменения'
    )

    class Meta:
        verbose_name = 'Отзыв'
        verbose_name_plural = 'Отзывы'
        ordering = ['-created_at']

        constraints = [
            # Один покупатель — один отзыв на блюдо
            models.UniqueConstraint( # UniqueConstraint обеспечивает уникальность комбинации полей
                fields=['customer', 'product'],
                name='unique_customer_product_review'
            ),

            # Защита диапазона оценки на уровне БД
            models.CheckConstraint( #CheckConstraint проверяет выполнение заданного условия на уровне базы данных
                condition=models.Q(
                    rating__gte=1,
                    rating__lte=5
                ),
                name='review_rating_between_1_and_5'
            )
        ]

    def __str__(self):
        return f'{self.product} — {self.rating}/5'


