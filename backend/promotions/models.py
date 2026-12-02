from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator


class PromoCode(models.Model):

    # Уникальный код промокода
    code = models.CharField(
        max_length=50,
        unique=True,
        verbose_name='Промокод'
    )

    # Размер скидки в процентах
    discount_percent = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(100)
        ],
        verbose_name='Скидка (%)'
    )

    # Минимальная стоимость заказа для применения скидки
    min_order_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name='Минимальная сумма заказа'
    )

    # Начало действия промокода
    valid_from = models.DateTimeField(
        verbose_name='Действует с'
    )

    # Окончание действия промокода
    valid_until = models.DateTimeField(
        verbose_name='Действует до'
    )

    # Максимальное количество применений
    # NULL — количество применений не ограничено
    max_uses = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        verbose_name='Лимит применений'
    )

    # Сколько раз промокод уже использовали
    used_count = models.PositiveIntegerField(
        default=0,
        verbose_name='Количество применений'
    )

    # Возможность отключить промокод вручную
    is_active = models.BooleanField(
        default=True,
        verbose_name='Активен'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата создания'
    )

    class Meta:
        verbose_name = 'Промокод'
        verbose_name_plural = 'Промокоды'

        ordering = ['-created_at']

        # Защита бизнес-логики на уровне PostgreSQL
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    discount_percent__gte=1,
                    discount_percent__lte=100
                ),
                name='promo_discount_between_1_and_100'
            ),

            models.CheckConstraint(
                condition=models.Q(min_order_amount__gte=0),
                name='promo_min_amount_non_negative'
            ),

            # F() позволяет обращаться к значению другого поля модели непосредственно при формировании запроса
            # или ограничения базы данных.
            models.CheckConstraint(
                condition=models.Q(
                    valid_until__gt=models.F('valid_from')
                ),
                name='promo_valid_date_range'
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(max_uses__isnull=True)
                    | models.Q(max_uses__gte=1)
                ),
                name='promo_positive_max_uses'
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(max_uses__isnull=True)
                    | models.Q(
                        used_count__lte=models.F('max_uses')
                    )
                ),
                name='promo_usage_within_limit'
            ),
        ]

    def __str__(self):
        return f'{self.code} — {self.discount_percent}%'


