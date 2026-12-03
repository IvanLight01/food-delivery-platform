from django.db import models
from django.conf import settings




""" ЗАКАЗ КЛИЕНТА """
class Order(models.Model):

    # Статусы заказа
    class Status(models.TextChoices):
        NEW = 'NEW', 'Новый'
        CONFIRMED = 'CONFIRMED', 'Подтверждён'
        COOKING = 'COOKING', 'Готовится'
        READY = 'READY', 'Готов'
        DELIVERING = 'DELIVERING', 'Доставляется'
        COMPLETED = 'COMPLETED', 'Завершён'
        CANCELLED = 'CANCELLED', 'Отменён'

    # Способ получения заказа
    class FulfillmentMethod(models.TextChoices):
        DELIVERY = 'DELIVERY', 'Доставка'
        PICKUP = 'PICKUP', 'Самовывоз'

    # Способ оплаты заказа
    class PaymentMethod(models.TextChoices):
        CASH = 'CASH', 'Наличными при получении'
        CARD = 'CARD', 'Картой при получении'

    # Состояние оплаты заказа
    class PaymentStatus(models.TextChoices):
        UNPAID = 'UNPAID', 'Не оплачен'
        PAID = 'PAID', 'Оплачен'

    # Кто оформил заказ.
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='orders',
        verbose_name='Клиент',
    )

    # Идемпотентный ключ
    idempotency_key = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        verbose_name='Ключ идемпотентности',
    )

    # Отпечаток запроса
    request_hash = models.CharField(
        max_length=64, # SHA-256 в шестнадцатеричном представлении даёт строку из 64 символов.
        null=True,
        blank=True,
        verbose_name='Отпечаток запроса',
    )

    # Как покупатель хочет получить заказ
    fulfillment_method = models.CharField(
        max_length=20,
        choices=FulfillmentMethod.choices,
        default=FulfillmentMethod.DELIVERY,
        verbose_name='Способ получения'
    )

    # Выбранная покупателем точка самовывоза
    pickup_location = models.ForeignKey(
        'orders.PickupLocation',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='orders',
        verbose_name='Точка самовывоза'
    )

    # Адрес точки на момент оформления заказа
    pickup_address_snapshot = models.TextField(
        blank=True,
        default='',
        verbose_name='Адрес самовывоза при оформлении'
    )

    # Адрес пока храним обычным текстом.
    delivery_address = models.TextField(
        blank=True,
        default='',
        verbose_name='Адрес доставки',
    )

    # Как покупатель планирует оплатить заказ
    payment_method = models.CharField(
        max_length=10,
        choices=PaymentMethod.choices,
        default=PaymentMethod.CASH,
        verbose_name='Способ оплаты'
    )

    # Получены ли деньги за заказ
    payment_status = models.CharField(
        max_length=10,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
        verbose_name='Статус оплаты'
    )

    # Причина отмены заказа — заполняется сотрудником
    cancellation_reason = models.TextField(
        blank=True,
        default='',
        verbose_name='Причина отмены'
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        verbose_name='Статус',
    )

    # Итоговая сумма заказа.
    total_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name='Стоимость заказа',
    )

    # Промокод, применённый при оформлении заказа
    promo_code = models.ForeignKey(
        'promotions.PromoCode',
        on_delete=models.PROTECT, # PROTECT - Django запретит удаление использованного промокода
        null=True,
        blank=True,
        related_name='orders',
        verbose_name='Промокод'
    )

    # Название промокода на момент оформления
    promo_code_snapshot = models.CharField(
        max_length=50,
        blank=True,
        default='',
        verbose_name='Применённый код'
    )

    # Стоимость заказа до применения скидки
    subtotal = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name='Стоимость без скидки'
    )

    # Фактическая сумма скидки
    discount_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name='Сумма скидки'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата создания',
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Дата изменения',
    )



    class Meta:
        verbose_name = 'Заказ'
        verbose_name_plural = 'Заказы'
        # PostgreSQL будет контролировать уникальность сочетания двух значений: клиента и ключа.
        constraints = [
            models.UniqueConstraint(
                fields=['customer', 'idempotency_key'],
                name='unique_customer_idempotency_key',
            ),
        ]

    def __str__(self):
        return f'Заказ №{self.pk} — {self.customer.username}'




""" Определённое блюдо и его количество """
class OrderItem(models.Model):

    # К какому заказу относится позиция.
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE, # позиции удаляются вместе с заказом
        related_name='items',
        verbose_name='Заказ',
    )

    # Какое блюдо заказали.
    product = models.ForeignKey(
        'menu.Product',
        on_delete=models.PROTECT,
        related_name='order_items',
        verbose_name='Блюдо',
    )

    # Сохраняем название на момент покупки.
    product_name = models.CharField(
        max_length=200,
        verbose_name='Название блюда при покупке',
    )

    # Сохраняем цену на момент покупки.
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name='Цена при покупке',
    )
    quantity = models.PositiveIntegerField(
        verbose_name='Количество наборов ',
    )

    def __str__(self):
        return f'{self.product_name} × {self.quantity}'

    @property
    def line_total(self):
        return self.price * self.quantity

    class Meta:
        verbose_name = 'Позиция заказа'
        verbose_name_plural = 'Позиции заказа'

""" Точка самовывоза заказов """
class PickupLocation(models.Model):

    # Повар или администратор, которому принадлежит точка
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='pickup_locations',
        verbose_name='Владелец точки'
    )

    # Название, которое увидит покупатель
    name = models.CharField(
        max_length=150,
        verbose_name='Название точки'
    )

    # Адрес получения заказа
    address = models.TextField(
        verbose_name='Адрес самовывоза'
    )

    # Можно ли сейчас выбрать эту точку
    is_active = models.BooleanField(
        default=True,
        verbose_name='Активна'
    )

    def __str__(self):
        return f'{self.name} — {self.address}'

    class Meta:
        verbose_name = 'Точка самовывоза'
        verbose_name_plural = 'Точки самовывоза'