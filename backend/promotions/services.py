from decimal import Decimal, ROUND_HALF_UP
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import PromoCode

# *, lock=False	Требует передавать параметр lock по имени
def validate_promo_code(code, order_amount, *, lock=False):
    """Проверяем возможность применения промокода."""

    # Убираем лишние пробелы
    code = code.strip()

    queryset = PromoCode.objects.all()

    # При оформлении заказа блокируем запись промокода
    if lock:
        queryset = queryset.select_for_update()

    # Ищем промокод в базе данных
    promo = queryset.filter(code=code).first()

    # Проверяем существование
    if promo is None:
        raise ValidationError({
            'promo_code': 'Промокод не найден.'
        })

    # Проверяем активность
    if not promo.is_active:
        raise ValidationError({
            'promo_code': 'Промокод неактивен.'
        })

    # Получаем текущее время с учётом часового пояса
    now = timezone.now()

    # Проверяем начало действия
    if now < promo.valid_from:
        raise ValidationError({
            'promo_code': 'Промокод ещё не действует.'
        })

    # Проверяем окончание действия
    if now >= promo.valid_until:
        raise ValidationError({
            'promo_code': 'Срок действия промокода истёк.'
        })

    # Проверяем минимальную сумму заказа
    if order_amount < promo.min_order_amount:
        raise ValidationError({
            'promo_code': (
                f'Минимальная сумма заказа: '
                f'{promo.min_order_amount} руб.'
            )
        })

    # Проверяем доступное количество применений
    if (
        promo.max_uses is not None
        and promo.used_count >= promo.max_uses
    ):
        raise ValidationError({
            'promo_code': 'Лимит применений исчерпан.'
        })

    # Возвращаем проверенный объект промокода
    return promo


def calculate_discount(order_amount, promo):
    """Рассчитываем сумму скидки."""

    discount = (
        order_amount * Decimal(promo.discount_percent)
        / Decimal('100')
    )

    # Округляем денежную сумму до копеек
    # quantize - Округляет Decimal до необходимой точности
    # ROUND_HALF_UP - Округляет половину в сторону увеличения абсолютного значения
    return discount.quantize(
        Decimal('0.01'),
        rounding=ROUND_HALF_UP
    )