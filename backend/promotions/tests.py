from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import PromoCode
from .services import validate_promo_code, calculate_discount

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from menu.models import Category, Product
from orders.models import Order, OrderItem

User = get_user_model()


class PromoCodeTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        now = timezone.now()

        # Создаём тестовый промокод
        cls.promo = PromoCode.objects.create(
            code='FOOD10',
            discount_percent=10,
            min_order_amount=Decimal('1000.00'),
            valid_from=now - timedelta(days=1),
            valid_until=now + timedelta(days=1),
            max_uses=10,
            is_active=True
        )

    # 1. Действующий промокод
    def test_valid_promo_code(self):
        promo = validate_promo_code(
            'FOOD10',
            Decimal('5900.00')
        )

        self.assertEqual(promo.pk, self.promo.pk)

    # 2. Правильный расчёт скидки
    def test_calculate_discount(self):
        discount = calculate_discount(
            Decimal('5900.00'),
            self.promo
        )

        self.assertEqual(discount, Decimal('590.00'))

    # 3. Несуществующий промокод
    def test_invalid_promo_code(self):
        with self.assertRaises(ValidationError):
            validate_promo_code(
                'UNKNOWN',
                Decimal('5900.00')
            )

    # 4. Неактивный промокод
    def test_inactive_promo_code(self):
        self.promo.is_active = False
        self.promo.save(update_fields=['is_active'])

        with self.assertRaises(ValidationError):
            validate_promo_code(
                'FOOD10',
                Decimal('5900.00')
            )

    # 5. Просроченный промокод
    def test_expired_promo_code(self):
        now = timezone.now()

        # timedelta() — позволяет прибавлять или вычитать промежутки времени.
        self.promo.valid_from = now - timedelta(days=3)
        self.promo.valid_until = now - timedelta(days=1)

        self.promo.save(
            update_fields=['valid_from', 'valid_until']
        )

        # assertRaises() — проверяет, что при выполнении кода возникает ожидаемое исключение.
        # В данном случае возникновение ошибки означает, что тест успешно пройден
        with self.assertRaises(ValidationError):
            validate_promo_code(
                'FOOD10',
                Decimal('5900.00')
            )

    # 6. Промокод ещё не начал действовать
    def test_future_promo_code(self):
        now = timezone.now()

        self.promo.valid_from = now + timedelta(days=1)
        self.promo.valid_until = now + timedelta(days=2)

        self.promo.save(
            update_fields=['valid_from', 'valid_until']
        )

        with self.assertRaises(ValidationError):
            validate_promo_code(
                'FOOD10',
                Decimal('5900.00')
            )

    # 7. Минимальная сумма заказа не достигнута
    def test_min_order_amount(self):
        with self.assertRaises(ValidationError):
            validate_promo_code(
                'FOOD10',
                Decimal('500.00')
            )

    # 8. Лимит применений исчерпан
    def test_promo_usage_limit(self):
        self.promo.used_count = 10
        self.promo.save(update_fields=['used_count'])

        with self.assertRaises(ValidationError):
            validate_promo_code(
                'FOOD10',
                Decimal('5900.00')
            )

    # 9. Промокод без ограничения применений
    def test_unlimited_promo_code(self):
        self.promo.max_uses = None
        self.promo.used_count = 1000
        self.promo.save(
            update_fields=['max_uses', 'used_count']
        )

        promo = validate_promo_code(
            'FOOD10',
            Decimal('5900.00')
        )

        self.assertEqual(promo.pk, self.promo.pk)

    # 10. Правильное округление до копеек
    def test_discount_rounding(self):
        discount = calculate_discount(
            Decimal('1000.05'),
            self.promo
        )

        self.assertEqual(discount, Decimal('100.01'))


class PromoCheckAPITests(TestCase):

    @classmethod
    def setUpTestData(cls):
        # Создаём тестового покупателя
        cls.customer = User.objects.create_user(
            username='promo_api_customer',
            email='promo_api@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Создаём категорию и блюдо
        category = Category.objects.create(
            name='Супы'
        )

        cls.product = Product.objects.create(
            category=category,
            name='Борщ',
            price=Decimal('1000.00'),
            quantity=10,
            is_active=True
        )

        now = timezone.now()

        # Создаём действующий промокод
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

    def check_promo(self, code='FOOD10', quantity=2):
        """Вспомогательный метод отправки запроса."""

        return self.client.post(
            '/api/promotions/check/',
            {
                'promo_code': code,
                'items': [
                    {
                        'product': self.product.id,
                        'quantity': quantity
                    }
                ]
            },
            format='json'
        )

    # 1. Проверяем правильность расчёта скидки
    def test_promo_check_success(self):
        response = self.check_promo()

        self.assertEqual(response.status_code, 200)

        # Проверяем каждое денежное значение в ответе Django
        self.assertEqual(
            response.data['subtotal'],
            '2000.00'
        )

        self.assertEqual(
            response.data['discount_amount'],
            '200.00'
        )

        self.assertEqual(
            response.data['total_price'],
            '1800.00'
        )

    # 2. Предварительная проверка не изменяет БД
    def test_promo_check_does_not_change_database(self):

        # Проверяем один промокод дважды
        response1 = self.check_promo()
        response2 = self.check_promo()

        self.assertEqual(response1.status_code, 200)
        self.assertEqual(response2.status_code, 200)

        # Проверяем актуальный счётчик применений
        self.promo.refresh_from_db()
        self.assertEqual(self.promo.used_count, 0)

        # Проверяем, что остатки не списались
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

        # Проверка промокода не создаёт заказ
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)

    # 3. Несуществующий промокод
    def test_invalid_promo_returns_400(self):
        response = self.check_promo(code='UNKNOWN')

        self.assertEqual(response.status_code, 400)

        # Проверяем, что ошибка относится
        # именно к промокоду
        self.assertIn('promo_code', response.data)

    # 4. Недостаточное количество порций
    def test_insufficient_stock_returns_400(self):

        # На складе 10 порций, запрашиваем 11
        response = self.check_promo(quantity=11)

        self.assertEqual(response.status_code, 400)
        self.assertIn('items', response.data)

        # Остаток не должен измениться
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    # 5. Проверка без авторизации
    def test_unauthenticated_promo_check(self):

        # Убираем принудительную авторизацию
        self.client.force_authenticate(user=None)

        response = self.check_promo()

        # Неавторизованный пользователь
        # не должен получить доступ к API
        self.assertEqual(response.status_code, 401)
