from decimal import Decimal
from rest_framework.test import APITestCase

from users.models import User
from menu.models import Category, Product
from orders.models import Order, OrderItem
from .models import Review


class ReviewTests(APITestCase):

    # @classmethod и setUpTestData() позволяют создать общие тестовые данные
    # один раз для всего класса тестов
    @classmethod
    def setUpTestData(cls):

        # Создаём покупателя
        cls.customer = User.objects.create_user(
            username='review_customer',
            email='review_customer@example.com',
            password='testpass123',
            role='CUSTOMER'
        )

        # Создаём второго покупателя
        cls.other_customer = User.objects.create_user(
            username='other_customer',
            email='other_customer@example.com',
            password='testpass123',
            role='CUSTOMER'
        )

        # Создаём категорию
        cls.category = Category.objects.create(
            name='Основные блюда'
        )

        # Создаём блюдо
        cls.product = Product.objects.create(
            category=cls.category,
            name='Лазанья',
            price=Decimal('900.00'),
            is_active=True
        )

        # Создаём завершённый заказ
        cls.order = Order.objects.create(
            customer=cls.customer,
            status=Order.Status.COMPLETED,
            delivery_address='Тестовый адрес',
            total_price=Decimal('900.00')
        )

        # Добавляем блюдо в заказ
        OrderItem.objects.create(
            order=cls.order,
            product=cls.product,
            product_name=cls.product.name,
            price=cls.product.price,
            quantity=1
        )

    # Проверяем создание отзыва после покупки
    def test_customer_can_review_purchased_product(self):

        self.client.force_authenticate(user=self.customer)

        response = self.client.post(
            '/api/reviews/',
            {
                'product': self.product.id,
                'rating': 5,
                'comment': 'Очень вкусно!'
            },
            format='json'
        )

        # Отзыв успешно создан
        self.assertEqual(response.status_code, 201)

        # Проверяем сохранённые данные
        review = Review.objects.get()

        self.assertEqual(review.rating, 5)
        self.assertEqual(review.customer, self.customer)

    # Запрещаем отзыв без покупки блюда
    def test_customer_cannot_review_without_purchase(self):

        self.client.force_authenticate(user=self.other_customer)

        response = self.client.post(
            '/api/reviews/',
            {
                'product': self.product.id,
                'rating': 1,
                'comment': 'Не понравилось'
            },
            format='json'
        )

        # Сервер должен отклонить отзыв
        self.assertEqual(response.status_code, 400)

        # В базе не должно быть отзывов
        self.assertEqual(Review.objects.count(), 0)

    """ Тест на запрет повторного отзыва(защита от накрутки рейтинга) """
    def test_customer_cannot_create_duplicate_review(self):

        # Создаём существующий отзыв
        Review.objects.create(
            customer=self.customer,
            product=self.product,
            rating=5
        )

        self.client.force_authenticate(user=self.customer)

        # Пытаемся повторно оценить блюдо
        response = self.client.post(
            '/api/reviews/',
            {
                'product': self.product.id,
                'rating': 4
            },
            format='json'
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Review.objects.count(), 1)

    """ Тест на запрет недопустимой оценки """
    def test_invalid_rating_is_rejected(self):

        self.client.force_authenticate(user=self.customer)

        # Проверяем нижнюю и верхнюю границы
        # subTest() позволяет проверить несколько значений в одном тестовом методе и показывает,
        # на каком именно значении произошла ошибка.
        for rating in (0, 6):
            with self.subTest(rating=rating):

                response = self.client.post(
                    '/api/reviews/',
                    {
                        'product': self.product.id,
                        'rating': rating
                    },
                    format='json'
                )

                self.assertEqual(response.status_code, 400)

        self.assertEqual(Review.objects.count(), 0)

    """ Тест на редактирование собственного отзыва (покупатель может менять мнение) """
    def test_customer_can_update_own_review(self):

        review = Review.objects.create(
            customer=self.customer,
            product=self.product,
            rating=4
        )

        self.client.force_authenticate(user=self.customer)

        # Изменяем оценку
        response = self.client.patch(
            f'/api/reviews/{review.id}/',
            {'rating': 5},
            format='json'
        )

        self.assertEqual(response.status_code, 200)

        # Получаем актуальные данные из PostgreSQL
        review.refresh_from_db()

        self.assertEqual(review.rating, 5)

    """ Тест на защиту чужого отзыва от редактирования """
    def test_customer_cannot_update_another_review(self):

        review = Review.objects.create(
            customer=self.customer,
            product=self.product,
            rating=5
        )

        # Авторизуемся под другим покупателем
        self.client.force_authenticate(
            user=self.other_customer
        )

        response = self.client.patch(
            f'/api/reviews/{review.id}/',
            {'rating': 1},
            format='json'
        )

        # Недостаточно прав
        self.assertEqual(response.status_code, 403)

        review.refresh_from_db()

        # Первоначальная оценка не изменилась
        self.assertEqual(review.rating, 5)

    """ Тест на расчет среднего рейтинга при скрытых отзывов администратором """
    # Здесь создаём отзывы непосредственно через ORM, намеренно обходя сериализатор:
    # задача этого теста — проверить расчёт рейтинга, а не факт покупки
    def test_average_rating_excludes_hidden_reviews(self):

        # Первый опубликованный отзыв
        Review.objects.create(
            customer=self.customer,
            product=self.product,
            rating=5
        )

        # Второй опубликованный отзыв
        Review.objects.create(
            customer=self.other_customer,
            product=self.product,
            rating=4
        )

        # Создаём третьего покупателя
        third_customer = User.objects.create_user(
            username='third_customer',
            email='third@example.com',
            password='testpass123',
            role='CUSTOMER'
        )

        # Скрытый администратором отзыв
        Review.objects.create(
            customer=third_customer,
            product=self.product,
            rating=1,
            is_active=False
        )

        # Получаем данные блюда
        response = self.client.get(
            f'/api/menu/products/{self.product.id}/'
        )

        self.assertEqual(response.status_code, 200)

        # Учитываем только опубликованные отзывы
        self.assertEqual(
            response.data['average_rating'], 4.5
        )

        self.assertEqual(
            response.data['reviews_count'], 2
        )