from rest_framework import serializers
from .models import Review
from orders.models import Order, OrderItem


class ReviewSerializer(serializers.ModelSerializer):

    # Имя автора отзыва
    customer_name = serializers.CharField(
        source='customer.username',
        read_only=True
    )

    class Meta:
        model = Review

        fields = (
            'id',
            'customer',
            'customer_name',
            'product',
            'rating',
            'comment',
            'is_active',
            'created_at',
            'updated_at',
        )

        # Поля, которыми управляет сервер
        read_only_fields = (
            'customer',
            'is_active',
            'created_at',
            'updated_at',
        )

    def validate(self, attrs):

        # Получаем текущего пользователя
        user = self.context['request'].user

        # При редактировании используем ранее выбранное блюдо
        product = attrs.get(
            'product',
            self.instance.product if self.instance else None
        )

        # Запрещаем менять блюдо существующего отзыва
        if self.instance and product != self.instance.product:
            raise serializers.ValidationError({
                'product': 'Нельзя изменить блюдо отзыва.'
            })

        # Проверяем наличие завершённого заказа с этим блюдом
        has_purchased = OrderItem.objects.filter(
            order__customer=user,
            order__status=Order.Status.COMPLETED,
            product=product
        ).exists()

        if not has_purchased:
            raise serializers.ValidationError(
                'Можно оценивать только полученные блюда.'
            )

        # Проверяем наличие ранее оставленного отзыва
        existing_reviews = Review.objects.filter(
            customer=user,
            product=product
        )

        # При редактировании исключаем текущий отзыв
        if self.instance:
            existing_reviews = existing_reviews.exclude(
                pk=self.instance.pk
            )

        if existing_reviews.exists():
            raise serializers.ValidationError(
                'Вы уже оставили отзыв на это блюдо.'
            )

        return attrs