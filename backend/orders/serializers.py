from rest_framework import serializers
from .models import Order, OrderItem, PickupLocation
from django.db import transaction
from collections import defaultdict
from menu.models import Product
from drf_spectacular.utils import extend_schema_field
from decimal import Decimal
from django.db.models import F

from promotions.services import (validate_promo_code,calculate_discount)


class OrderStatusChangeSerializer(serializers.Serializer):
    """Данные для изменения статуса заказа."""

    status = serializers.ChoiceField(
        choices=[
            ('CONFIRMED', 'Подтверждён'),
            ('COOKING', 'Готовится'),
            ('READY', 'Готов'),
            ('DELIVERING', 'Доставляется'),
            ('COMPLETED', 'Завершён'),
            ('CANCELLED', 'Отменён'),
        ]
    )


class OrderItemSerializer(serializers.ModelSerializer):
    # line_total — это @property в модели, но всё равно объявим явно,
    # чтобы формат был строкой с 2 знаками после точки (для денег).
    line_total = serializers.SerializerMethodField()
    quantity = serializers.IntegerField(min_value=1)

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'product',  # id блюда (для ссылки)
            'product_name',  # имя на момент покупки (сохранено в модели)
            'price',  # цена на момент покупки
            'quantity',
            'line_total',  # price × quantity
        )
        read_only_fields = ('product_name', 'price', 'line_total')

    @extend_schema_field(serializers.CharField)
    def get_line_total(self, obj):
        # obj.line_total — это @property из модели. Возвращаем как строку.
        return f'{obj.line_total:.2f}'


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, allow_empty=False)  # Позволяет отправлять заказ вместе с позициями в одном JSON

    promo_code = serializers.CharField(
        max_length=50,
        required=False, # Можно оформить заказ без промокода
        allow_blank=True, # Разрешена пустая строка
        write_only=True # Поле используется только для входящих данных
    )

    class Meta:
        model = Order
        fields = (
            'id',
            'customer',
            'fulfillment_method',  # DELIVERY или PICKUP
            'payment_method',  # CASH или CARD — выбирает покупатель
            'payment_status',  # UNPAID или PAID — устанавливает сервер
            'pickup_location',  # Выбранная точка самовывоза
            'pickup_address_snapshot',  # Адрес на момент заказа
            'delivery_address',
            'status',
            'subtotal',
            'promo_code',
            'promo_code_snapshot',
            'discount_amount',
            'total_price',
            'items',
            'created_at',
            'updated_at',
            'cancellation_reason',
        )
        read_only_fields = ('customer',
                            'status',
                            'total_price',
                            'subtotal',
                            'promo_code_snapshot',
                            'discount_amount',
                            'pickup_address_snapshot',
                            'payment_status',
                            'created_at',
                            'updated_at',
                            'cancellation_reason',)

    # Проверяем способ получения заказа
    def validate(self, attrs):
        # При создании заказа по умолчанию используется доставка.
        # При редактировании учитываем уже сохранённый способ получения.
        method = attrs.get(
            'fulfillment_method',
            self.instance.fulfillment_method
            if self.instance else Order.FulfillmentMethod.DELIVERY
        )

        # Получаем адрес покупателя
        address = attrs.get(
            'delivery_address',
            self.instance.delivery_address if self.instance else ''
        )

        # Получаем выбранную точку самовывоза
        pickup_location = attrs.get(
            'pickup_location',
            self.instance.pickup_location if self.instance else None
        )

        if method == Order.FulfillmentMethod.DELIVERY:
            # Для курьерской доставки адрес обязателен
            if not address or not address.strip():
                raise serializers.ValidationError({
                    'delivery_address': 'Укажите адрес доставки.'
                })

        elif method == Order.FulfillmentMethod.PICKUP:
            # При самовывозе обязательно выбрать точку
            if pickup_location is None:
                raise serializers.ValidationError({
                    'pickup_location': 'Выберите точку самовывоза.'
                })

            # Определяем, выбирается ли новая точка
            is_new_pickup = (
                    self.instance is None
                    or self.instance.fulfillment_method != Order.FulfillmentMethod.PICKUP
                    or self.instance.pickup_location_id != pickup_location.id
            )

            # Новая точка должна быть активной
            if is_new_pickup and not pickup_location.is_active:
                raise serializers.ValidationError({
                    'pickup_location': 'Эта точка самовывоза недоступна.'
                })


        return attrs


    def validate_items(self, items):
        # Проверяем каждое блюдо в заказе
        for item in items:
            product = item['product']
            requested_quantity = item['quantity']

            # Нельзя заказывать блюда, снятые с продажи
            if not product.is_active:
                raise serializers.ValidationError(
                    f'Блюдо "{product.name}" недоступно для заказа.'
                )

        return items


    """
        @transaction.atomic гарантирует, что связанные операции с базой данных выполняются как единое целое:
        если создание заказа завершится ошибкой, изменения внутри транзакции будут отменены.
    """
    @transaction.atomic # обеспечивает принцип «либо всё, либо ничего»
    def create(self, validated_data):
        items_data = validated_data.pop('items')

        # Извлекаем текстовый промокод из входящих данных
        promo_code_text = validated_data.pop('promo_code', '').strip()

        # Извлекаем пользователя из контекста запроса
        user = self.context['request'].user

        # Суммируем количество одинаковых продуктов
        requested = defaultdict(int)

        for item_data in items_data:
            product_id = item_data['product'].id
            requested[product_id] += item_data['quantity']

        # Блокируем продукты в одинаковом порядке,
        # чтобы уменьшить риск взаимных блокировок
        products = {
            product.id: product
            for product in Product.objects
            .select_for_update() # метод Django ORM, который запрашивает блокировку строк базы данных до завершения транзакции.
            .filter(id__in=requested)
            .order_by('id')
        }

        # Проверяем актуальные остатки и активность
        for product_id, quantity in requested.items():
            product = products[product_id]

            if not product.is_active:
                raise serializers.ValidationError(
                    f'Блюдо "{product.name}" недоступно для заказа.'
                )

            if product.quantity is not None and quantity > product.quantity:
                raise serializers.ValidationError(
                    f'Недостаточно порций блюда "{product.name}". '
                    f'Доступно: {product.quantity}.'
                )

        # Обновляем данные продуктов для дальнейшего создания заказа
        for item_data in items_data:
            item_data['product'] = products[item_data['product'].id]

        # Списываем остатки
        for product_id, quantity in requested.items():
            product = products[product_id]

            if product.quantity is not None:
                product.quantity -= quantity
                product.save(update_fields=['quantity'])

        # Подготавливаем адрес точки выдачи
        pickup_location = validated_data.get('pickup_location')

        if validated_data.get('fulfillment_method') == Order.FulfillmentMethod.PICKUP:
            # Сохраняем адрес, который был актуален при оформлении
            validated_data['pickup_address_snapshot'] = pickup_location.address
            validated_data['delivery_address'] = ''
        else:
            # Для доставки точка самовывоза не требуется
            validated_data['pickup_location'] = None
            validated_data['pickup_address_snapshot'] = ''

        # Создаем пустой заказ
        order = Order.objects.create(customer=user, **validated_data)

        total_price = Decimal('0.00')
        order_items_to_create = []

        # Обрабатываем каждую позицию в заказе
        for item_data in items_data:
            product = item_data['product']
            quantity = item_data['quantity']

            # Подтягиваем актуальную цену и название из меню
            current_price = product.price
            current_name = product.name

            total_price += current_price * quantity

            order_items_to_create.append(
                OrderItem(
                    order=order,
                    product=product,
                    product_name=current_name,
                    price=current_price,
                    quantity=quantity
                )
            )

        # Массовое сохранение позиций в БД за один запрос (Оптимизация производительности)
        OrderItem.objects.bulk_create(order_items_to_create)

        # Сохраняем финальную стоимость в заказ
        # Сохраняем стоимость блюд до применения скидки
        order.subtotal = total_price
        order.discount_amount = Decimal('0.00')

        # Если покупатель указал промокод
        if promo_code_text:

            # Проверяем промокод и блокируем его строку в БД
            promo = validate_promo_code(
                promo_code_text,
                order.subtotal,
                lock=True
            )

            # Рассчитываем фактическую скидку
            order.discount_amount = calculate_discount(
                order.subtotal,
                promo
            )

            # Сохраняем связь и историческое название
            order.promo_code = promo
            order.promo_code_snapshot = promo.code

            # Увеличиваем счётчик непосредственно в PostgreSQL
            promo.used_count = F('used_count') + 1
            promo.save(update_fields=['used_count'])

        # Рассчитываем окончательную стоимость заказа
        order.total_price = (
            order.subtotal - order.discount_amount
        )

        # Сохраняем заказ со всеми денежными значениями
        order.save()

        return order



    @transaction.atomic
    def update(self, instance, validated_data):
        # Получаем позиции из запроса, если они переданы
        items_data = validated_data.pop('items', None)

        # Блокируем текущий заказ до окончания транзакции
        instance = Order.objects.select_for_update().get(pk=instance.pk)

        # Промокод применяется только при создании заказа
        if 'promo_code' in validated_data:
            raise serializers.ValidationError({
                'promo_code': (
                    'Промокод можно применить только '
                    'при оформлении нового заказа.'
                )
            })

        # Защищаем состав заказа с применённой скидкой
        if instance.promo_code_id is not None and items_data is not None:
            raise serializers.ValidationError({
                'items': (
                    'Нельзя изменить состав заказа '
                    'с применённым промокодом.'
                )
            })

        # Определяем способ получения после обновления
        method = validated_data.get(
            'fulfillment_method',
            instance.fulfillment_method
        )

        if method == Order.FulfillmentMethod.DELIVERY:
            # При доставке очищаем данные самовывоза
            validated_data['pickup_location'] = None
            validated_data['pickup_address_snapshot'] = ''

        else:
            # Получаем новую или уже выбранную точку выдачи
            pickup = validated_data.get(
                'pickup_location',
                instance.pickup_location
            )

            # Адрес обновляем только при смене способа или точки
            if (
                    instance.fulfillment_method != Order.FulfillmentMethod.PICKUP
                    or instance.pickup_location_id != pickup.id
            ):
                validated_data['pickup_address_snapshot'] = pickup.address

            # При самовывозе адрес доставки клиента не нужен
            validated_data['delivery_address'] = ''

        # Если покупатель не меняет блюда, обновляем только обычные поля
        if items_data is None:
            for field, value in validated_data.items():
                setattr(instance, field, value)

            instance.save()
            return instance

        # Сохраняем количество каждого блюда до изменения заказа
        old_counts = {}

        for item in instance.items.all():
            product_id = item.product_id

            # Складываем количества, если блюдо встречается несколько раз
            old_counts[product_id] = (
                    old_counts.get(product_id, 0) + item.quantity
            )

        # Подсчитываем новые количества блюд
        new_counts = {}

        if items_data is not None:
            for item_data in items_data:
                product_id = item_data['product'].id
                quantity = item_data['quantity']

                # Суммируем количества одинаковых блюд
                new_counts[product_id] = (
                        new_counts.get(product_id, 0) + quantity
                )

        # Собираем ID всех товаров из старого и нового заказа
        product_ids = set(old_counts) | set(new_counts)

        # Вычисляем изменение количества для каждого товара
        differences = {}

        for product_id in product_ids:
            old_quantity = old_counts.get(product_id, 0)
            new_quantity = new_counts.get(product_id, 0)

            differences[product_id] = new_quantity - old_quantity

        # Получаем товары и блокируем их строки в PostgreSQL
        products = {
            product.id: product
            for product in Product.objects
            .select_for_update() # блокирует строки товаров до завершения транзакции
            .filter(id__in=product_ids) # находит нужные товары
            .order_by('id') # задаёт одинаковый порядок блокировки, снижая риск взаимных блокировок
        }

        # Проверяем, хватит ли товара после изменения заказа
        for product_id, difference in differences.items():
            product = products[product_id]

            # Если количество увеличилось, нужно дополнительно списать товар
            if difference > 0:
                # Проверяем, что блюдо доступно для заказа
                if not product.is_active:
                    raise serializers.ValidationError(
                        f'Блюдо "{product.name}" недоступно для заказа.'
                    )

                # None означает неограниченный остаток
                if product.quantity is not None and difference > product.quantity:
                    raise serializers.ValidationError(
                        f'Недостаточно порций блюда "{product.name}".'
                    )

        # Если проверки прошли, изменяем остатки в PostgreSQL
        for product_id, difference in differences.items():
            product = products[product_id]

            if product.quantity is not None:
                # Положительная разница — списываем
                # Отрицательная разница — возвращаем
                product.quantity -= difference
                product.save(update_fields=['quantity'])





        # Обновляем обычные поля, например адрес доставки
        for field, value in validated_data.items():
            setattr(instance, field, value)

        # Если список блюд передан, обновляем состав заказа
        if items_data is not None:
            total_price = 0
            new_items = []

            for item_data in items_data:
                product = item_data['product']
                quantity = item_data['quantity']

                # Используем актуальную цену из базы данных
                total_price += product.price * quantity

                new_items.append(
                    OrderItem(
                        order=instance,
                        product=product,
                        product_name=product.name,
                        price=product.price,
                        quantity=quantity
                    )
                )

            # Удаляем старые позиции
            instance.items.all().delete()

            # Сохраняем новые позиции
            OrderItem.objects.bulk_create(new_items)

            # Обновляем итоговую стоимость
            # Обновляем стоимость заказа без промокода
            instance.subtotal = total_price
            instance.discount_amount = Decimal('0.00')
            instance.total_price = total_price

        # Сохраняем изменения заказа
        instance.save()

        return instance

class PickupLocationSerializer(serializers.ModelSerializer):
    """Данные точки самовывоза для покупателя."""

    class Meta:
        model = PickupLocation
        fields = ('id', 'name', 'address')
        read_only_fields = fields