from decimal import Decimal
from collections import defaultdict

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError
from drf_spectacular.utils import extend_schema, OpenApiExample

from menu.models import Product
from .serializers import (PromoCheckSerializer,PromoCheckResponseSerializer)
from .services import (validate_promo_code, calculate_discount)


class PromoCheckView(APIView):

    # Проверять промокоды могут авторизованные пользователи
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Предварительная проверка промокода',
        description=(
            'Рассчитывает скидку по актуальным ценам блюд. '
            'Не создаёт заказ и не расходует промокод.'
        ),
        request=PromoCheckSerializer,
        responses={
            200: PromoCheckResponseSerializer,
            400: {'description': 'Некорректные данные'},
        },
        # Наглядный пример успешного ответа для Swagger
        examples=[
            OpenApiExample(
                'Успешное применение промокода',
                value={
                    'promo_code': 'FOOD10',
                    'discount_percent': 10,
                    'subtotal': '7000.00',
                    'discount_amount': '700.00',
                    'total_price': '6300.00',
                },
                response_only=True,
                status_codes=['200']
            )
        ],
    )
    def post(self, request):

        # Проверяем структуру входящего JSON
        serializer = PromoCheckSerializer(data=request.data)
        # raise_exception=True автоматичеаски возвращает ошибку 400 при неправильных данных
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data

        # Суммируем количества одинаковых блюд
        requested = defaultdict(int)

        for item in data['items']:
            requested[item['product']] += item['quantity']

        # Получаем все нужные блюда одним запросом
        # in_bulk - Получаем объекты из БД в виде словаря, где ключ — ID объекта
        products = Product.objects.in_bulk(requested.keys())

        subtotal = Decimal('0.00')

        for product_id, quantity in requested.items():

            # Получаем блюдо из словаря
            product = products.get(product_id)

            # Проверяем существование и активность
            if product is None or not product.is_active:
                raise ValidationError({
                    'items': 'Одно из блюд недоступно.'
                })

            # Проверяем актуальные остатки
            if (
                product.quantity is not None
                and quantity > product.quantity
            ):
                raise ValidationError({
                    'items': (
                        f'Недостаточно порций блюда '
                        f'"{product.name}".'
                    )
                })

            # Используем цену из БД, а не из браузера
            subtotal += product.price * quantity

        # Проверяем промокод без блокировки строки
        promo = validate_promo_code(
            data['promo_code'],
            subtotal
        )

        # Рассчитываем предварительную скидку
        discount = calculate_discount(subtotal, promo)

        # Подготавливаем ответ для React
        result = {
            'promo_code': promo.code,
            'discount_percent': promo.discount_percent,
            'subtotal': subtotal,
            'discount_amount': discount,
            'total_price': subtotal - discount,
        }

        # Форматируем денежные значения через сериализатор
        response_serializer = PromoCheckResponseSerializer(
            result
        )

        return Response(response_serializer.data)
