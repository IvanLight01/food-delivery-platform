""" УЧУ DJANGO САМОСТОЯТЕЛЬНО ИСКАТЬ ОШИБКИ """
# В терминале:
# E — ошибка выполнения теста.
# F — тест выполнился, но проверка не прошла.
# . — тест успешно пройден.

from django.test import TestCase, TransactionTestCase
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from django.db import close_old_connections
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from promotions.models import PromoCode
from .models import Order, OrderItem, PickupLocation
from .views import OrderViewSet
from menu.models import Category, Product
from django.core import mail


User = get_user_model()

""" Тесты на определение разрешений """
class OrderPermissionTests(TestCase):

    def setUp(self):
        # Создаём тестового повара
        self.cook = User.objects.create_user(
            username='test_cook',
            email='cook@test.example',
            password='TestPassword123!',
            role='COOK'
        )

        # Создаём тестового клиента
        self.customer = User.objects.create_user(
            username='test_customer',
            email='customer@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Второй клиент — посторонний пользователь
        self.other_customer = User.objects.create_user(
            username='other_customer',
            email='other_customer@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Создаём завершённый заказ
        self.order = Order.objects.create(
            customer=self.customer,
            delivery_address='Старый адрес',
            status='COMPLETED'
        )

        # Создаём инструмент APIClient для отправки API-запросов
        self.client = APIClient()

    """ Запрет изменения завершённого заказа """
    def test_cook_cannot_edit_completed_order(self):
        # Авторизуемся как повар
        self.client.force_authenticate(user=self.cook) # force_authenticate(user=self.cook) — позволяет тестовому API-клиенту
                                                       # выполнять запросы от имени повара без отдельного получения JWT.
                                                       # Так мы проверяем именно права доступа.

        # Пытаемся изменить завершённый заказ
        response = self.client.patch(
            f'/api/orders/{self.order.id}/',
            {'delivery_address': 'Новый адрес'},
            format='json'
        )

        # Проверяем, что Django запретил изменение
        self.assertEqual(response.status_code, 403)

        # Проверяем данные непосредственно в базе
        # Мы проверяем не только ответ сервера, но и то, что данные действительно не изменились.
        self.order.refresh_from_db()

        self.assertEqual(
            self.order.delivery_address,
            'Старый адрес'
        )


    """ Запрет смены статуса клиентом """
    def test_customer_cannot_change_order_status(self):
        # Авторизуемся как клиент
        self.client.force_authenticate(user=self.customer)

        # Пытаемся изменить статус заказа
        response = self.client.post(
            f'/api/orders/{self.order.id}/change_status/',
            {'status': 'COOKING'},
            format='json'
        )

        # Клиенту запрещено управлять статусами
        self.assertEqual(response.status_code, 403)

        # Проверяем, что статус в базе не изменился
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'COMPLETED')


    """ Защита чужих заказов """
    def test_customer_cannot_view_other_customer_order(self):
        # Авторизуемся как посторонний клиент
        self.client.force_authenticate(
            user=self.other_customer
        )

        # Пытаемся просмотреть чужой заказ
        response = self.client.get(
            f'/api/orders/{self.order.id}/'
        )

        # Чужой заказ не должен быть доступен
        self.assertEqual(response.status_code, 404)


    """ Пересчёт стоимости при изменении количества """
    def test_customer_can_update_new_order(self):
        # 1. Создаём категорию и блюдо
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        # 2. Создаём новый заказ клиента
        order = Order.objects.create(
            customer=self.customer,
            delivery_address='Старый адрес',
            status='NEW',
            total_price=Decimal('1800.00')
        )

        # 3. Добавляем две порции лазаньи
        OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            price=product.price,
            quantity=2
        )

        # 4. Авторизуемся как владелец заказа
        self.client.force_authenticate(
            user=self.customer
        )

        # 5. Клиент меняет количество на три
        response = self.client.patch(
            f'/api/orders/{order.id}/',
            {
                'items': [
                    {
                        'product': product.id,
                        'quantity': 3
                    }
                ]
            },
            format='json'
        )

        # 6. Проверяем HTTP-ответ
        self.assertEqual(response.status_code, 200)

        # 7. Проверяем что новая стоимость сохранилась в PostgreSQL
        order.refresh_from_db()

        self.assertEqual(
            order.total_price,
            Decimal('2700.00')
        )

        # 8. Проверяем количество порций
        item = order.items.get()

        self.assertEqual(item.quantity, 3)
        self.assertEqual(item.price, Decimal('900.00'))


    """ Запрет заказа недоступного блюда """
    def test_cannot_order_inactive_product(self):
        # Создаём категорию
        category = Category.objects.create(
            name='Основные блюда'
        )

        # Создаём блюдо, недоступное для заказа
        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=False
        )

        # Авторизуемся как клиент
        self.client.force_authenticate(
            user=self.customer
        )

        # Пытаемся создать заказ
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Тестовый адрес',
                'items': [
                    {
                        'product': product.id,
                        'quantity': 2
                    }
                ]
            },
            format='json'
        )

        # Django должен отклонить заказ
        self.assertEqual(response.status_code, 400)

        # Проверяем, что заказ не создан
        self.assertEqual(
            Order.objects.filter(
                customer=self.customer,
                status='NEW'
            ).count(),
            0
        )


    """ Запрет отрицательного количества """
    def test_cannot_order_negative_quantity(self):
        # Создаём категорию
        category = Category.objects.create(
            name='Основные блюда'
        )

        # Создаём доступное блюдо
        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        # Авторизуемся как клиент
        self.client.force_authenticate(
            user=self.customer
        )

        # Запоминаем количество заказов до запроса
        orders_before = Order.objects.count()

        # Отправляем недопустимое количество
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Тестовый адрес',
                'items': [
                    {
                        'product': product.id,
                        'quantity': -5
                    }
                ]
            },
            format='json'
        )

        # Проверяем, что сервер отклонил запрос
        self.assertEqual(response.status_code, 400)

        # Проверяем, что заказ не появился в БД
        self.assertEqual(
            Order.objects.count(),
            orders_before
        )


    """ Защита от подмены цены """
    def test_customer_cannot_override_order_price(self):
        # Создаём категорию
        category = Category.objects.create(
            name='Основные блюда'
        )

        # Создаём лазанью с настоящей ценой
        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        # Авторизуемся как клиент
        self.client.force_authenticate(user=self.customer)

        # Отправляем заказ с подменённой ценой
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Тестовый адрес',
                'total_price': '2.00',
                'items': [
                    {
                        'product': product.id,
                        'quantity': 2,
                        'price': '1.00'
                    }
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY = 'price-protection-test-123' # отправляем запрос с ключом, чтоб тест проверял именно цену, а не отсутстствие заголовка с ключом
        )

        # Заказ должен успешно создаться
        self.assertEqual(response.status_code, 201)

        # Проверяем стоимость, сохранённую в БД
        order = Order.objects.get(id=response.data['id'])

        self.assertEqual(
            order.total_price,
            Decimal('1800.00')
        )

        # Проверяем цену позиции заказа
        item = order.items.get()

        self.assertEqual(
            item.price,
            Decimal('900.00')
        )

    """ Защита от создания заказа без Idempotency-Key
        и проверка, что кол-во заказов не изменилось """
    def test_create_order_without_idempotency_key_returns_400(self):
        """Без Idempotency-Key заказ не должен создаваться."""

        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        data = {
            'delivery_address': 'ул. Пушкина, 10',
            'items': [
                {
                    'product': product.id,
                    'quantity': 2
                }
            ]
        }

        count_before = Order.objects.count()

        # Намеренно НЕ передаём HTTP_IDEMPOTENCY_KEY
        response = self.client.post(
            '/api/orders/',
            data,
            format='json'
        )

        # Сервер должен отклонить запрос
        self.assertEqual(response.status_code, 400)

        # В базе не должно появиться нового заказа
        self.assertEqual(
            Order.objects.count(),
            count_before
        )


    """ Запрет на создание заказа, если был обнаружен ключ из пробелов """
    def test_create_order_with_blank_idempotency_key_returns_400(self):
        """Ключ из пробелов не должен разрешать создание заказа."""

        self.client.force_authenticate(user=self.customer)

        count_before = Order.objects.count()

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': []
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='   '
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            Order.objects.count(),
            count_before
        )

        self.assertEqual(
            response.data['detail'],
            'Idempotency-Key header is required.'
        )

    """ Тестирование граничного значения ключа """
    def test_create_order_with_too_long_idempotency_key_returns_400(self):
        """Ключ длиннее 100 символов должен отклоняться."""

        self.client.force_authenticate(user=self.customer)

        # Создаём ключ длиной 101 символ
        long_key = 'a' * 101

        count_before = Order.objects.count()

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': []
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=long_key
        )

        # Сервер должен отклонить слишком длинный ключ
        self.assertEqual(response.status_code, 400)

        # Заказ не должен появиться в базе
        self.assertEqual(
            Order.objects.count(),
            count_before
        )

        # Проверяем конкретную причину ошибки
        self.assertEqual(
            response.data['detail'],
            'Idempotency-Key must not exceed 100 characters.'
        )

    """ Проверяет: успешное создание заказа,
        появление одной записи в базе
        и сохранение полного ключа без обрезания """
    def test_create_order_with_100_character_idempotency_key(self):
        """Ключ длиной ровно 100 символов должен приниматься."""

        # Подготавливаем блюдо
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Создаём ключ ровно из 100 символов
        key = 'a' * 100

        count_before = Order.objects.count()

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {
                        'product': product.id,
                        'quantity': 2
                    }
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY=key
        )

        # Запрос должен успешно создать заказ
        self.assertEqual(response.status_code, 201)

        # Проверяем, что появился ровно один заказ
        self.assertEqual(
            Order.objects.count(),
            count_before + 1
        )

        # Проверяем, что ключ сохранился полностью
        order = Order.objects.get(id=response.data['id'])
        self.assertEqual(order.idempotency_key, key)

    """ тест на защиту от повторной отправки уведомления на email """
    def test_new_order_sends_email_once(self):
        # Создаём категорию и блюдо
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        data = {
            'delivery_address': 'Тестовый адрес',
            'items': [
                {'product': product.id, 'quantity': 1}
            ]
        }

        # Выполняем функции, зарегистрированные через on_commit
        with self.captureOnCommitCallbacks(execute=True): # Перехватывает функции, зарегистрированные через on_commit()

            # Создаём заказ
            response1 = self.client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY='email-test-123'
            )

            # Повторяем тот же запрос
            response2 = self.client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY='email-test-123'
            )

        # Проверяем ответы сервера
        self.assertEqual(response1.status_code, 201)
        self.assertEqual(response2.status_code, 200)

        # Проверяем, что отправлено только одно письмо
        self.assertEqual(len(mail.outbox), 1) # mail.outbox - Список писем, отправленных во время тестирования

        # Проверяем получателя
        self.assertEqual(
            mail.outbox[0].to, # Получатель первого письма
            [self.cook.email]
        )

        # Проверяем номер заказа в теме письма
        self.assertEqual(
            mail.outbox[0].subject, # Тема первого письма
            f"Новый заказ №{response1.data['id']}"
        )

    """ Защита от повторного последовательного запроса """
    def test_repeated_order_request_returns_same_order(self):
            """Повторный запрос с тем же ключом не должен создавать второй заказ."""
            # Создаём категорию и блюдо
            category = Category.objects.create(
                name='Основные блюда'
            )

            product = Product.objects.create(
                category=category,
                name='Лазанья',
                price=Decimal('900.00'),
                is_active=True
            )

            # Авторизуем клиента
            self.client.force_authenticate(user=self.customer)

            # Данные заказа
            data = {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {
                        'product': product.id,
                        'quantity': 2
                    }
                ]
            }

            # Запоминаем количество существующих заказов
            count_before = Order.objects.filter(
                customer=self.customer
            ).count()

            # Отправляем первый запрос
            response1 = self.client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY='test-order-123'
            )

            # Повторяем запрос с тем же ключом
            response2 = self.client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY='test-order-123'
            )

            # Проверяем ответы
            self.assertEqual(response1.status_code, 201)
            self.assertEqual(response2.status_code, 200)

            # Оба ответа должны указывать на один заказ
            self.assertEqual(
                response1.data['id'],
                response2.data['id']
            )

            # Проверяем количество заказов в базе
            count_after = Order.objects.filter(
                customer=self.customer
            ).count()

            self.assertEqual(count_after, count_before + 1)

    """ Ответ 409 при повторном ключе с другими данными """
    def test_same_key_with_different_data_returns_409(self):
        """Один ключ нельзя использовать для разных заказов."""
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        first_data = {
            'delivery_address': 'ул. Пушкина, 10',
            'items': [
                {'product': product.id, 'quantity': 2}
            ]
        }

        second_data = {
            'delivery_address': 'ул. Пушкина, 10',
            'items': [
                {'product': product.id, 'quantity': 5}
            ]
        }

        count_before = Order.objects.count()

        response1 = self.client.post(
            '/api/orders/',
            first_data,
            format='json',
            HTTP_IDEMPOTENCY_KEY='conflict-test-123'
        )

        response2 = self.client.post(
            '/api/orders/',
            second_data,
            format='json',
            HTTP_IDEMPOTENCY_KEY='conflict-test-123'
        )

        self.assertEqual(response1.status_code, 201)
        self.assertEqual(response2.status_code, 409)

        self.assertEqual(
            Order.objects.count(),
            count_before + 1
        )

    """ Запрет на заказ блюда, если установлен is_active=False,
        при этом блюда в наличии есть. """
    def test_customer_cannot_order_inactive_product(self):
        """Покупатель не должен заказывать неактивное блюдо."""

        # Создаём категорию
        category = Category.objects.create(
            name='Основные блюда'
        )

        # Создаём блюдо, которое недоступно для заказа
        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=False
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Запоминаем количество заказов
        count_before = Order.objects.count()

        # Пытаемся заказать неактивное блюдо
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {
                        'product': product.id,
                        'quantity': 2
                    }
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='inactive-product-test-123'
        )

        # Сервер должен отклонить заказ
        self.assertEqual(response.status_code, 400)

        # Проверяем, что сервер отклонил именно неактивное блюдо
        self.assertIn(
            'недоступно для заказа',
            str(response.data['items'])
        )

        # В базе не должно появиться нового заказа
        self.assertEqual(
            Order.objects.count(),
            count_before
        )

    """ Завпрет на заказ больше чем установленно в quantity.
        И не допустимость создания заказа. """
    def test_customer_cannot_order_more_than_available(self):
        """Нельзя заказать больше порций, чем есть в наличии."""

        category = Category.objects.create(name='Основные блюда')

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=3,
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        count_before = Order.objects.count()

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {'product': product.id, 'quantity': 5}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='stock-test-123'
        )

        # Ожидаем отказ
        self.assertEqual(response.status_code, 400)

        # Заказ не должен создаваться
        self.assertEqual(Order.objects.count(), count_before)


    """ Проверка списания остатков """
    def test_order_creation_decreases_product_stock(self):
        """После создания заказа остаток блюда уменьшается."""

        # Создаём категорию
        category = Category.objects.create(
            name='Основные блюда'
        )

        # Создаём блюдо с остатком 10 порций
        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Создаём заказ на 3 порции
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {
                        'product': product.id,
                        'quantity': 3
                    }
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='stock-decrease-test-123'
        )

        # Заказ должен успешно создаться
        self.assertEqual(response.status_code, 201)

        # Получаем обновлённый остаток из PostgreSQL
        # Метод, который заново загружает данные блюда
        # Объект product может содержать старое значение в памяти Python, если не использовать этот метод
        product.refresh_from_db()

        # Было 10, заказали 3, должно остаться 7
        self.assertEqual(product.quantity, 7)

    """ Суммарное списание одинаковых блюд """
    def test_duplicate_product_items_decrease_stock_correctly(self):
        """Одинаковые блюда в заказе должны суммироваться при списании."""

        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {'product': product.id, 'quantity': 4},
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='duplicate-stock-test-123'
        )

        # Заказ успешно создаётся
        self.assertEqual(response.status_code, 201)

        # Загружаем обновлённое количество из PostgreSQL
        product.refresh_from_db()

        # Должно остаться 10 - (4 + 3) = 3
        self.assertEqual(product.quantity, 3)

    """ Защита от повторного списания блюд """
    def test_repeated_order_does_not_decrease_stock_twice(self):
        """Повторный запрос не должен списывать остаток дважды."""

        # Создаём категорию и блюдо с запасом 10 порций
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        data = {
            'delivery_address': 'ул. Пушкина, 10',
            'items': [
                {
                    'product': product.id,
                    'quantity': 3
                }
            ]
        }

        # Первый запрос создаёт заказ
        response1 = self.client.post(
            '/api/orders/',
            data,
            format='json',
            HTTP_IDEMPOTENCY_KEY='repeat-stock-test-123'
        )

        self.assertEqual(response1.status_code, 201)

        product.refresh_from_db()
        self.assertEqual(product.quantity, 7)

        # Повторяем тот же запрос с тем же ключом
        response2 = self.client.post(
            '/api/orders/',
            data,
            format='json',
            HTTP_IDEMPOTENCY_KEY='repeat-stock-test-123'
        )

        # Сервер возвращает уже созданный заказ
        self.assertEqual(response2.status_code, 200)

        # ID заказов должны совпадать
        self.assertEqual(
            response1.data['id'],
            response2.data['id']
        )

        # Проверяем, что порции не списались повторно
        product.refresh_from_db()
        self.assertEqual(product.quantity, 7)

        # В базе должен быть только один заказ
        self.assertEqual(
            Order.objects.filter(
                customer=self.customer,
                idempotency_key='repeat-stock-test-123'
            ).count(),
            1
        )


    """ Отмена заказа восстанавливает остаток продукта на складе """
    def test_cancelling_order_restores_product_stock(self):
        """Отмена нового заказа возвращает списанные порции."""

        # Создаём категорию и блюдо
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Покупатель оформляет заказ
        self.client.force_authenticate(user=self.customer)

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='cancel-stock-test-123'
        )

        self.assertEqual(response.status_code, 201)

        order_id = response.data['id']

        # Проверяем списание: 10 - 3 = 7
        product.refresh_from_db()
        self.assertEqual(product.quantity, 7)

        # Для смены статуса используем администратора
        self.client.force_authenticate(user=self.cook)

        # Отменяем заказ с указанием причины
        response = self.client.post(
            f'/api/orders/{order_id}/change_status/',
            {
                'status': 'CANCELLED',
                'cancellation_reason': 'Закончились ингредиенты'
            },
            format='json'
        )

        # Проверяем успешную отмену
        self.assertEqual(response.status_code, 200)

        # Получаем актуальные данные
        product.refresh_from_db()

        # Остаток должен восстановиться: 7 + 3 = 10
        self.assertEqual(product.quantity, 10)

        # Статус заказа должен быть CANCELLED
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, Order.Status.CANCELLED)

        # Проверяем, что причина отмены сохранилась
        self.assertEqual(
            order.cancellation_reason,
            'Закончились ингредиенты'
        )

        # Повторно пытаемся отменить тот же заказ
        response2 = self.client.post(
            f'/api/orders/{order_id}/change_status/',
            {'status': 'CANCELLED'},
            format='json'
        )

        # Повторный переход запрещён
        self.assertEqual(response2.status_code, 400)

        # Остаток не должен увеличиться второй раз
        product.refresh_from_db()
        self.assertEqual(product.quantity, 10)


    """ Запрещает отменять заказ после статуса COOKING """
    def test_cannot_cancel_order_after_cooking_started(self):
        """Нельзя отменить заказ после начала приготовления."""

        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Покупатель создаёт заказ
        self.client.force_authenticate(user=self.customer)

        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='cooking-cancel-test-123'
        )

        self.assertEqual(response.status_code, 201)
        order_id = response.data['id']

        # Повар меняет статус заказа
        self.client.force_authenticate(user=self.cook)

        for new_status in ['CONFIRMED', 'COOKING']:
            response = self.client.post(
                f'/api/orders/{order_id}/change_status/',
                {'status': new_status},
                format='json'
            )
            self.assertEqual(response.status_code, 200)

        # Пытаемся отменить уже готовящийся заказ
        response = self.client.post(
            f'/api/orders/{order_id}/change_status/',
            {'status': 'CANCELLED'},
            format='json'
        )

        # Отмена запрещена
        self.assertEqual(response.status_code, 400)

        # Статус должен остаться COOKING
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, Order.Status.COOKING)

        # Списанные порции не возвращаются
        product.refresh_from_db()
        self.assertEqual(product.quantity, 7)


    """ Возможность покупателю отменить свой собственный заказ """
    def test_customer_can_cancel_own_order(self):
        """Покупатель может отменить свой новый заказ."""

        # Создаём блюдо с остатком 10 порций
        category = Category.objects.create(
            name='Основные блюда'
        )

        product = Product.objects.create(
            category=category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Создаём заказ на 3 порции
        create_response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='customer-cancel-test-123'
        )

        self.assertEqual(create_response.status_code, 201)
        order_id = create_response.data['id']

        # После создания заказа осталось 7 порций
        product.refresh_from_db()
        self.assertEqual(product.quantity, 7)

        # Покупатель отменяет собственный заказ
        cancel_response = self.client.post(
            f'/api/orders/{order_id}/cancel/',
            format='json'
        )

        # Отмена должна пройти успешно
        self.assertEqual(cancel_response.status_code, 200)

        # Статус заказа изменился
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, Order.Status.CANCELLED)

        # Остаток восстановился
        product.refresh_from_db()
        self.assertEqual(product.quantity, 10)

        # Покупатель повторно пытается отменить тот же заказ
        second_response = self.client.post(
            f'/api/orders/{order_id}/cancel/',
            format='json'
        )

        # Повторная отмена должна быть запрещена
        self.assertEqual(second_response.status_code, 400)

        # Проверяем, что статус остался CANCELLED
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)

        # Продукты не должны возвращаться на склад второй раз
        product.refresh_from_db()
        self.assertEqual(product.quantity, 10)


    """ Покупатель не имеет право отменять и видеть заказ другого покупателя """
    def test_customer_cannot_cancel_another_customers_order(self):
        """Покупатель не может отменить чужой заказ."""

        # Создаём заказ, принадлежащий первому покупателю
        order = Order.objects.create(
            customer=self.customer,
            delivery_address='ул. Пушкина, 10',
            status=Order.Status.NEW,
        )

        # Используем отдельного покупателя для этого теста.
        # get_or_create не создаст дубликат username.
        other_customer, created = User.objects.get_or_create(
            username='other_customer',
            defaults={'role': 'CUSTOMER'}
        )

        # Второй покупатель пытается отменить чужой заказ
        self.client.force_authenticate(user=other_customer)

        response = self.client.post(
            f'/api/orders/{order.id}/cancel/',
            format='json'
        )

        # Чужой заказ недоступен
        self.assertEqual(response.status_code, 404)

        # Статус заказа не изменился
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.NEW)

    """ Тест на пересчет остатков при редактировании заказа """
    def test_updating_order_updates_product_stock(self):
        """При изменении заказа остатки на складе должны пересчитываться."""

        # Создаём категорию и блюдо.
        category = Category.objects.create(name='Пицца')

        product = Product.objects.create(
            category=category,
            name='Маргарита',
            price=Decimal('500.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя.
        self.client.force_authenticate(user=self.customer)

        # Создаём заказ на две пиццы.
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'ул. Ленина, 15',
                'items': [
                    {'product': product.id, 'quantity': 2}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='stock-update-test-001'
        )

        self.assertEqual(response.status_code, 201)

        order_id = response.data['id']

        # После покупки должно остаться 8 пицц.
        product.refresh_from_db()
        self.assertEqual(product.quantity, 8)

        # Покупатель меняет количество с двух пицц на три.
        response = self.client.patch(
            f'/api/orders/{order_id}/',
            {
                'items': [
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json'
        )

        self.assertEqual(response.status_code, 200)

        # Цена заказа должна пересчитаться.
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.total_price, Decimal('1500.00'))

        # Теперь на складе должно остаться 7 пицц, а не 8.
        product.refresh_from_db()
        self.assertEqual(product.quantity, 7)

    """ Тест на изменение адреса в заказе и сохранение остатков на складе """
    def test_updating_address_does_not_change_stock(self):
        """Изменение адреса не должно влиять на склад."""

        category = Category.objects.create(name='Пицца')

        product = Product.objects.create(
            category=category,
            name='Маргарита',
            price=Decimal('500.00'),
            quantity=10,
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        # Создаём заказ на две пиццы
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Старый адрес',
                'items': [
                    {'product': product.id, 'quantity': 2}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='address-update-test-001'
        )

        self.assertEqual(response.status_code, 201)
        order_id = response.data['id']

        # Изменяем только адрес
        response = self.client.patch(
            f'/api/orders/{order_id}/',
            {'delivery_address': 'Новый адрес'},
            format='json'
        )

        self.assertEqual(response.status_code, 200)

        # Проверяем новый адрес
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.delivery_address, 'Новый адрес')

        # Остаток не должен измениться после редактирования адреса
        product.refresh_from_db()
        self.assertEqual(product.quantity, 8)

    """ Тест на разрешение Django изменять заказ при допролнительном списании продукта """
    def test_update_order_uses_only_additional_stock(self):
        """При редактировании учитываем только дополнительные порции."""

        category = Category.objects.create(name='Пицца')

        product = Product.objects.create(
            category=category,
            name='Маргарита',
            price=Decimal('500.00'),
            quantity=5,
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        # Создаём заказ на 3 пиццы
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Ленина, 15',
                'items': [
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='additional-stock-test-001'
        )

        self.assertEqual(response.status_code, 201)
        order_id = response.data['id']

        # После заказа осталось 2 пиццы
        product.refresh_from_db()
        self.assertEqual(product.quantity, 2)

        # Увеличиваем заказ с 3 до 4 пицц
        response = self.client.patch(
            f'/api/orders/{order_id}/',
            {
                'items': [
                    {'product': product.id, 'quantity': 4}
                ]
            },
            format='json'
        )

        # Изменение должно быть разрешено
        self.assertEqual(response.status_code, 200)

        # Проверяем остаток после дополнительного списания
        product.refresh_from_db()
        self.assertEqual(product.quantity, 1)

        # Проверяем итоговую стоимость заказа
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.total_price, Decimal('2000.00'))

    """ Тест на нехватку порций при изменении заказа """
        # Django отклоняет недопустимое изменение,
        # не списывает лишние товары и не портит уже существующий заказ
    def test_cannot_increase_order_beyond_available_stock(self):
        """Нельзя увеличить заказ, если свободных порций недостаточно."""

        category = Category.objects.create(name='Пицца')

        product = Product.objects.create(
            category=category,
            name='Маргарита',
            price=Decimal('500.00'),
            quantity=5,
            is_active=True
        )

        self.client.force_authenticate(user=self.customer)

        # Создаём заказ на 3 пиццы
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Ленина, 15',
                'items': [
                    {'product': product.id, 'quantity': 3}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='insufficient-update-stock-001'
        )

        self.assertEqual(response.status_code, 201)
        order_id = response.data['id']

        # После оформления осталось 2 пиццы
        product.refresh_from_db()
        self.assertEqual(product.quantity, 2)

        # Пытаемся увеличить заказ с 3 до 6 пицц
        response = self.client.patch(
            f'/api/orders/{order_id}/',
            {
                'items': [
                    {'product': product.id, 'quantity': 6}
                ]
            },
            format='json'
        )

        # Django должен отказать
        self.assertEqual(response.status_code, 400)

        # Проверяем, что остаток на складе не изменился
        product.refresh_from_db()
        self.assertEqual(product.quantity, 2)

        # Проверяем, что старый заказ сохранился
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.total_price, Decimal('1500.00'))

        item = order.items.get()
        self.assertEqual(item.quantity, 3)

    """ Тест на проверку адреса доставки и списание со склада"""
    def test_delivery_without_address_returns_400(self):
        """Нельзя оформить доставку без адреса покупателя."""

        # Создаём категорию
        category = Category.objects.create(name='Супы')

        # Создаём доступное блюдо
        product = Product.objects.create(
            category=category,
            name='Борщ',
            price=Decimal('1000.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Пробуем оформить доставку без адреса
        response = self.client.post(
            '/api/orders/',
            {
                'fulfillment_method': 'DELIVERY',
                'delivery_address': '',
                'items': [
                    {'product': product.id, 'quantity': 1}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='delivery-no-address-test'
        )

        # Django должен вернуть ошибку
        self.assertEqual(response.status_code, 400)

        # Заказ не должен появиться в базе
        self.assertFalse(
            Order.objects.filter(
                idempotency_key='delivery-no-address-test'
            ).exists()
        )

    """ Тест на отсутствие адреса самовывоза и списание со склада """
    def test_pickup_without_location_returns_400(self):
        """Нельзя оформить самовывоз без выбора точки выдачи."""

        # Создаём блюдо
        category = Category.objects.create(name='Супы')

        product = Product.objects.create(
            category=category,
            name='Борщ',
            price=Decimal('1000.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Отправляем заказ без pickup_location
        response = self.client.post(
            '/api/orders/',
            {
                'fulfillment_method': 'PICKUP',
                'items': [
                    {'product': product.id, 'quantity': 1}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='pickup-no-location-test'
        )

        # Сервер обязан отклонить заказ
        self.assertEqual(response.status_code, 400)

        # Заказ не должен появиться в базе
        self.assertFalse(
            Order.objects.filter(
                idempotency_key='pickup-no-location-test'
            ).exists()
        )

        # Остатки блюда не должны измениться
        product.refresh_from_db()
        self.assertEqual(product.quantity, 10)

    """ Тест на самовывоз из закрытой точки вывоза """
    def test_pickup_inactive_location_returns_400(self):
        """Нельзя оформить самовывоз из закрытой точки."""

        # Создаём закрытую точку самовывоза
        pickup = PickupLocation.objects.create(
            owner=self.cook,
            name='Основная кухня',
            address='ул. Ленина, 10',
            is_active=False
        )

        # Создаём доступное блюдо
        category = Category.objects.create(name='Супы')

        product = Product.objects.create(
            category=category,
            name='Борщ',
            price=Decimal('1000.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Пытаемся заказать самовывоз из закрытой точки
        response = self.client.post(
            '/api/orders/',
            {
                'fulfillment_method': 'PICKUP',
                'pickup_location': pickup.id,
                'items': [
                    {'product': product.id, 'quantity': 1}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='pickup-inactive-test'
        )

        # Сервер должен отказать
        self.assertEqual(response.status_code, 400)

        # Заказ не должен сохраниться
        self.assertFalse(
            Order.objects.filter(
                idempotency_key='pickup-inactive-test'
            ).exists()
        )

        # Остатки не должны уменьшиться
        product.refresh_from_db()
        self.assertEqual(product.quantity, 10)


    """ Тест на успешный самовывоз - точка(адрес) сохраняется в БД """
    def test_pickup_order_saves_address_snapshot(self):
        """Самовывоз сохраняет адрес точки на момент заказа."""

        # Создаём активную точку самовывоза
        pickup = PickupLocation.objects.create(
            owner=self.cook,
            name='Основная кухня',
            address='ул. Ленина, 10',
            is_active=True
        )

        # Создаём блюдо с остатком 10 наборов
        category = Category.objects.create(name='Супы')

        product = Product.objects.create(
            category=category,
            name='Борщ',
            price=Decimal('1000.00'),
            quantity=10,
            is_active=True
        )

        # Авторизуем покупателя
        self.client.force_authenticate(user=self.customer)

        # Оформляем заказ с самовывозом
        response = self.client.post(
            '/api/orders/',
            {
                'fulfillment_method': 'PICKUP',
                'pickup_location': pickup.id,
                'items': [
                    {'product': product.id, 'quantity': 2}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='pickup-success-test'
        )

        # Заказ успешно создан
        self.assertEqual(response.status_code, 201)

        # Проверяем данные в PostgreSQL
        order = Order.objects.get(id=response.data['id'])

        self.assertEqual(order.fulfillment_method, 'PICKUP')
        self.assertEqual(order.pickup_location_id, pickup.id)
        self.assertEqual(
            order.pickup_address_snapshot,
            'ул. Ленина, 10'
        )
        self.assertEqual(order.delivery_address, '')
        self.assertEqual(order.total_price, Decimal('2000.00'))

        # Со склада списались именно 2 набора
        product.refresh_from_db()
        self.assertEqual(product.quantity, 8)

    """ Тест на сохранение первоначального адреса самовывоза """
    def test_pickup_address_snapshot_survives_location_change(self):
        """Старый заказ сохраняет первоначальный адрес самовывоза."""

        # Создаём точку выдачи
        pickup = PickupLocation.objects.create(
            owner=self.cook,
            name='Основная кухня',
            address='ул. Ленина, 10',
            is_active=True
        )

        # Создаём семейный набор
        category = Category.objects.create(name='Супы')

        product = Product.objects.create(
            category=category,
            name='Борщ',
            price=Decimal('1000.00'),
            quantity=10,
            is_active=True
        )

        # Покупатель оформляет самовывоз
        self.client.force_authenticate(user=self.customer)

        response = self.client.post(
            '/api/orders/',
            {
                'fulfillment_method': 'PICKUP',
                'pickup_location': pickup.id,
                'items': [
                    {'product': product.id, 'quantity': 1}
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='pickup-history-test'
        )

        self.assertEqual(response.status_code, 201)

        order = Order.objects.get(id=response.data['id'])

        # Запоминаем адрес, сохранённый в заказе
        self.assertEqual(
            order.pickup_address_snapshot,
            'ул. Ленина, 10'
        )

        # Повар переезжает и меняет адрес точки выдачи
        pickup.address = 'ул. Мира, 5'
        pickup.save(update_fields=['address'])

        # Повторно читаем заказ из базы
        order.refresh_from_db()

        # В истории заказа должен остаться СТАРЫЙ адрес
        self.assertEqual(
            order.pickup_address_snapshot,
            'ул. Ленина, 10'
        )

        # А у самой точки теперь НОВЫЙ адрес
        pickup.refresh_from_db()
        self.assertEqual(pickup.address, 'ул. Мира, 5')


""" Тесты на параллельное выполнение заказов """
class OrderConcurrencyTests(TransactionTestCase):
    """
    Проверяем создание заказов при одновременных запросах.

    """

    def setUp(self):
        self.customer = User.objects.create_user(
            username='concurrent_customer',
            email='concurrent@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        self.category = Category.objects.create(
            name='Основные блюда'
        )

        self.product = Product.objects.create(
            category=self.category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

    def send_order(self, barrier):
        # Подготавливаем подключение к базе для потока
        close_old_connections()

        try:
            # Создаём отдельный APIClient
            client = APIClient() # каждый поток создаёт собственный клиент
            client.force_authenticate(user=self.customer)

            data = {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {
                        'product': self.product.id,
                        'quantity': 2
                    }
                ]
            }

            # Ожидаем второй поток перед отправкой
            barrier.wait(timeout=5)

            # Отправляем запрос
            response = client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY='concurrent-test-123'
            )

            return response.status_code # возвращаем HTTP-статус для последующей проверки

        finally:
            # Освобождаем подключение этого потока
            close_old_connections()


    """ Отправка заказа в отдельном потоке """
    def send_stock_order(self, barrier, user, product_id, key):
        """Отправляет заказ из отдельного потока."""

        # У каждого потока собственное соединение с БД
        close_old_connections()

        try:
            # Создаём отдельный API-клиент
            client = APIClient()
            client.force_authenticate(user=user)

            data = {
                'delivery_address': 'ул. Пушкина, 10',
                'items': [
                    {
                        'product': product_id,
                        'quantity': 4
                    }
                ]
            }

            # Ждём, пока оба потока будут готовы
            barrier.wait(timeout=10)

            # Отправляем запрос с уникальным ключом
            response = client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY=key
            )

            return response.status_code

        finally:
            # Закрываем соединение этого потока
            close_old_connections()

    def send_promo_order(self, barrier, user, product_id, key):
        """Отправляем заказ с промокодом из отдельного потока."""

        # Подготавливаем отдельное подключение к БД
        close_old_connections()

        try:
            # Каждый поток использует собственный API-клиент
            client = APIClient()

            # Авторизуем конкретного покупателя
            client.force_authenticate(user=user)

            data = {
                'delivery_address': 'Тестовый адрес',
                'promo_code': 'FOOD10',
                'items': [
                    {
                        'product': product_id,
                        'quantity': 2
                    }
                ]
            }

            # Оба потока ждут друг друга,
            # чтобы начать отправку одновременно
            barrier.wait(timeout=10)

            response = client.post(
                '/api/orders/',
                data,
                format='json',
                HTTP_IDEMPOTENCY_KEY=key
            )

            # Возвращаем статус HTTP-ответа
            return response.status_code

        finally:
            # Закрываем соединения текущего потока
            from django.db import connections
            connections.close_all()

    def test_concurrent_orders_do_not_exceed_promo_limit(self):
        """Два покупателя претендуют на последнее применение."""

        # Создаём второго покупателя
        second_customer = User.objects.create_user(
            username='second_promo_customer',
            email='second_promo@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # У первого блюда достаточно порций
        self.product.quantity = 10
        self.product.save(update_fields=['quantity'])

        # Создаём другое блюдо для второго покупателя
        second_product = Product.objects.create(
            category=self.category,
            name='Борщ',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Создаём промокод только на одно применение
        now = timezone.now()

        promo = PromoCode.objects.create(
            code='FOOD10',
            discount_percent=10,
            min_order_amount=Decimal('1000.00'),
            valid_from=now - timedelta(days=1),
            valid_until=now + timedelta(days=1),
            max_uses=1,
            is_active=True
        )

        # Синхронизируем начало двух запросов
        barrier = Barrier(2)

        # Создаём пул из двух рабочих потоков
        with ThreadPoolExecutor(max_workers=2) as executor:

            # submit() запускает функцию в отдельном потоке
            futures = [
                executor.submit(
                    self.send_promo_order,
                    barrier,
                    self.customer,
                    self.product.id,
                    'promo-customer-1'
                ),

                executor.submit(
                    self.send_promo_order,
                    barrier,
                    second_customer,
                    second_product.id,
                    'promo-customer-2'
                )
            ]

            # result() получает результат выполнения потока
            statuses = [
                future.result()
                for future in futures
            ]

        # Один запрос успешный, второй отклонён
        self.assertEqual(sorted(statuses), [201, 400])

        # В базе должен быть только один заказ
        self.assertEqual(Order.objects.count(), 1)

        # Промокод должен быть использован ровно один раз
        promo.refresh_from_db()
        self.assertEqual(promo.used_count, 1)

        # Проверяем остатки обоих блюд
        self.product.refresh_from_db()
        second_product.refresh_from_db()

        # Было 20 порций, успешно заказали только 2
        self.assertEqual(
            self.product.quantity + second_product.quantity,
            18
        )

        # Проверяем стоимость успешного заказа
        order = Order.objects.get()

        self.assertEqual(
            order.discount_amount,
            Decimal('180.00')
        )

        self.assertEqual(
            order.total_price,
            Decimal('1620.00')
        )


    """ Защита от двойной продажи при параллельных зхаказах """
    def test_concurrent_orders_do_not_oversell_stock(self):
        """Два покупателя не могут купить больше доступного остатка."""

        # На складе всего 5 порций
        self.product.quantity = 5
        self.product.save(update_fields=['quantity'])

        # Создаём второго покупателя
        second_customer = User.objects.create_user(
            username='second_stock_customer',
            email='second_stock@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Синхронизируем начало двух запросов
        barrier = Barrier(2)

        # Отправляем два заказа одновременно
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    self.send_stock_order,
                    barrier,
                    self.customer,
                    self.product.id,
                    'stock-customer-1'
                ),
                executor.submit(
                    self.send_stock_order,
                    barrier,
                    second_customer,
                    self.product.id,
                    'stock-customer-2'
                )

            ]

            # Получаем HTTP-статусы обоих запросов
            statuses = [future.result() for future in futures]

        # Один заказ успешный, второй отклонён
        self.assertEqual(sorted(statuses), [201, 400]) # используем sorted(), потому что не знаем заранее, какой покупатель успеет первым

        # Получаем актуальный остаток из PostgreSQL
        self.product.refresh_from_db()

        # 5 - 4 = 1
        self.assertEqual(self.product.quantity, 1)

        # В базе должен быть ровно один заказ
        self.assertEqual(Order.objects.count(), 1)

    """ Проверка одновременного создания заказов с одинаковым ключом """
    def test_concurrent_orders_same_key(self):
        # Создаём барьер для двух потоков
        barrier = Barrier(2)

        # Запускаем два запроса
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(self.send_order, barrier)
                for _ in range(2)
            ]

            # Получаем результаты обоих запросов
            statuses = [
                future.result()
                for future in futures
            ]

        # Проверяем HTTP-ответы
        self.assertEqual(sorted(statuses), [200, 201])

        # Проверяем, что создан только один заказ
        self.assertEqual(
            Order.objects.filter(
                customer=self.customer,
                idempotency_key='concurrent-test-123'
            ).count(),
            1
        )

    """ Проверка состояния гонки при создании заказов """
    def test_race_condition_same_key(self):
        """Оба запроса проверяют ключ до создания заказа."""

        # Барьер перед отправкой запросов
        start_barrier = Barrier(2)

        # Барьер после поиска существующего заказа
        find_barrier = Barrier(2)

        # Сохраняем настоящий метод поиска
        original_find = OrderViewSet.find_order_by_key

        def synchronized_find(view, key):
            # Реально обращаемся к PostgreSQL
            result = original_find(view, key)

            # Если заказ не найден, ждём второй поток
            if result is None:
                find_barrier.wait(timeout=10)

            return result

        # Временно добавляем синхронизацию в поиск
        with patch.object(
                OrderViewSet,
                'find_order_by_key',
                synchronized_find
        ):
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = [
                    executor.submit(self.send_order, start_barrier)
                    for _ in range(2)
                ]

                statuses = [
                    future.result()
                    for future in futures
                ]

        # Один запрос создаёт заказ, второй получает существующий
        self.assertEqual(sorted(statuses), [200, 201])

        # В базе должен находиться ровно один заказ
        self.assertEqual(
            Order.objects.filter(
                customer=self.customer,
                idempotency_key='concurrent-test-123'
            ).count(),
            1
        )


class OrderPromoCodeTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        # Создаём покупателя
        cls.customer = User.objects.create_user(
            username='promo_customer',
            email='promo@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Создаём категорию и блюдо
        cls.category = Category.objects.create(
            name='Основные блюда'
        )

        cls.product = Product.objects.create(
            category=cls.category,
            name='Лазанья',
            price=Decimal('900.00'),
            quantity=10,
            is_active=True
        )

        # Создаём действующий промокод
        now = timezone.now()

        cls.promo = PromoCode.objects.create(
            code='FOOD10',
            discount_percent=10,
            min_order_amount=Decimal('1000.00'),
            valid_from=now - timedelta(days=1),
            valid_until=now + timedelta(days=1),
            max_uses=10,
            is_active=True
        )

    def setUp(self):
        # Авторизуем покупателя перед каждым тестом
        self.client = APIClient()
        self.client.force_authenticate(user=self.customer)

    def send_order(self, promo_code='FOOD10', key='promo-test'):
        """Вспомогательный метод создания заказа."""

        data = {
            'delivery_address': 'Тестовый адрес',
            'items': [
                {
                    'product': self.product.id,
                    'quantity': 2
                }
            ]
        }

        # Добавляем промокод, если он передан
        if promo_code is not None:
            data['promo_code'] = promo_code

        return self.client.post(
            '/api/orders/',
            data,
            format='json',
            HTTP_IDEMPOTENCY_KEY=key
        )

    # 1. Успешное создание заказа с промокодом
    def test_create_order_with_promo(self):
        response = self.send_order()

        self.assertEqual(response.status_code, 201)

        order = Order.objects.get(id=response.data['id'])

        self.assertEqual(order.subtotal, Decimal('1800.00'))
        self.assertEqual(order.discount_amount, Decimal('180.00'))
        self.assertEqual(order.total_price, Decimal('1620.00'))
        self.assertEqual(order.promo_code_id, self.promo.id)
        self.assertEqual(order.promo_code_snapshot, 'FOOD10')

        # Проверяем счётчик применений
        self.promo.refresh_from_db()
        self.assertEqual(self.promo.used_count, 1)

        # Проверяем списание остатков
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    # 2. Создание заказа без промокода
    def test_create_order_without_promo(self):
        response = self.send_order(promo_code=None)

        self.assertEqual(response.status_code, 201)

        order = Order.objects.get(id=response.data['id'])

        self.assertEqual(order.subtotal, Decimal('1800.00'))
        self.assertEqual(order.discount_amount, Decimal('0.00'))
        self.assertEqual(order.total_price, Decimal('1800.00'))
        self.assertIsNone(order.promo_code_id)

        self.promo.refresh_from_db()
        self.assertEqual(self.promo.used_count, 0)

    # 3. Недействительный промокод и откат транзакции
    def test_invalid_promo_rolls_back_order(self):
        response = self.send_order(promo_code='UNKNOWN')

        self.assertEqual(response.status_code, 400)
        self.assertIn('promo_code', response.data)

        # Заказ и его позиции не должны сохраниться
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)

        # Остатки должны остаться прежними
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

        self.promo.refresh_from_db()
        self.assertEqual(self.promo.used_count, 0)

    # 4. Защита от повторного применения промокода
    def test_repeated_order_does_not_use_promo_twice(self):
        response1 = self.send_order()
        response2 = self.send_order()

        self.assertEqual(response1.status_code, 201)
        self.assertEqual(response2.status_code, 200)

        self.assertEqual(
            response1.data['id'],
            response2.data['id']
        )

        self.assertEqual(Order.objects.count(), 1)

        self.promo.refresh_from_db()
        self.assertEqual(self.promo.used_count, 1)

        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    # 5. Проверка исчерпания лимита
    def test_promo_usage_limit(self):
        self.promo.max_uses = 1
        self.promo.save(update_fields=['max_uses'])

        response1 = self.send_order(key='first-order')
        response2 = self.send_order(key='second-order')

        self.assertEqual(response1.status_code, 201)
        self.assertEqual(response2.status_code, 400)
        self.assertIn('promo_code', response2.data)

        self.assertEqual(Order.objects.count(), 1)

        self.promo.refresh_from_db()
        self.assertEqual(self.promo.used_count, 1)

        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    # 6. Защита исторической стоимости
    def test_promo_change_does_not_change_old_order(self):
        response = self.send_order()

        self.assertEqual(response.status_code, 201)

        order = Order.objects.get(id=response.data['id'])

        # Администратор изменяет условия акции
        self.promo.discount_percent = 50
        self.promo.code = 'FOOD50'

        self.promo.save(
            update_fields=['discount_percent', 'code']
        )

        order.refresh_from_db()

        # Старый заказ сохраняет первоначальную скидку
        self.assertEqual(order.promo_code_snapshot, 'FOOD10')
        self.assertEqual(order.discount_amount, Decimal('180.00'))
        self.assertEqual(order.total_price, Decimal('1620.00'))

    # 7. Запрет изменения состава заказа со скидкой
    def test_cannot_update_items_with_promo(self):
        response = self.send_order()

        self.assertEqual(response.status_code, 201)

        order_id = response.data['id']

        response = self.client.patch(
            f'/api/orders/{order_id}/',
            {
                'items': [
                    {
                        'product': self.product.id,
                        'quantity': 3
                    }
                ]
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)

        order = Order.objects.get(id=order_id)

        self.assertEqual(order.items.get().quantity, 2)
        self.assertEqual(order.total_price, Decimal('1620.00'))

        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 8)

    # 8. Защита от подмены размера скидки
    def test_customer_cannot_override_discount(self):
        response = self.client.post(
            '/api/orders/',
            {
                'delivery_address': 'Тестовый адрес',
                'promo_code': 'FOOD10',
                'subtotal': '1.00',
                'discount_amount': '1799.00',
                'total_price': '1.00',
                'items': [
                    {
                        'product': self.product.id,
                        'quantity': 2
                    }
                ]
            },
            format='json',
            HTTP_IDEMPOTENCY_KEY='fake-discount-test'
        )

        self.assertEqual(response.status_code, 201)

        order = Order.objects.get(id=response.data['id'])

        self.assertEqual(order.subtotal, Decimal('1800.00'))
        self.assertEqual(order.discount_amount, Decimal('180.00'))
        self.assertEqual(order.total_price, Decimal('1620.00'))