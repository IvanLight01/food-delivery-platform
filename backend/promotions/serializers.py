from rest_framework import serializers

# Serializer - не создаём и не изменяем объект модели в PostgreSQL.
# Нам необходимо только проверить входящие данные и вернуть результат расчёта
class PromoItemSerializer(serializers.Serializer):
    """Одно блюдо из корзины покупателя."""

    # ID блюда из каталога
    product = serializers.IntegerField(min_value=1)

    # Количество заказанных наборов
    quantity = serializers.IntegerField(min_value=1)


class PromoCheckSerializer(serializers.Serializer):
    """Данные для предварительной проверки промокода."""

    promo_code = serializers.CharField(max_length=50)

    # Принимаем список блюд, пустая корзина запрещена
    items = PromoItemSerializer(
        many=True, # many=True означает, что принимаем список позиций, а не одно блюдо
        allow_empty=False
    )


class PromoCheckResponseSerializer(serializers.Serializer):
    """Формат успешного ответа Django."""

    promo_code = serializers.CharField()
    discount_percent = serializers.IntegerField()

    subtotal = serializers.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    discount_amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    total_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2
    )