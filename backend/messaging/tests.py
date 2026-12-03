from io import BytesIO # Работа с содержимым файла в оперативной памяти
from tempfile import TemporaryDirectory

from PIL import Image

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import FileSystemStorage

from rest_framework.test import APIClient

from orders.models import Order
from .models import OrderMessage
from django.db.models.deletion import ProtectedError


User = get_user_model()


class OrderMessageTests(TestCase):
    """Проверяем работу и безопасность чата."""

    @classmethod
    def setUpTestData(cls):
        # Владелец заказа
        cls.customer = User.objects.create_user(
            username='chat_customer',
            email='chat_customer@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Посторонний покупатель
        cls.other_customer = User.objects.create_user(
            username='chat_other',
            email='chat_other@test.example',
            password='TestPassword123!',
            role='CUSTOMER'
        )

        # Повар
        cls.cook = User.objects.create_user(
            username='chat_cook',
            email='chat_cook@test.example',
            password='TestPassword123!',
            role='COOK'
        )

        # Администратор
        cls.admin = User.objects.create_user(
            username='chat_admin',
            email='chat_admin@test.example',
            password='TestPassword123!',
            role='ADMIN'
        )

        # Создаём тестовый заказ покупателя
        cls.order = Order.objects.create(
            customer=cls.customer,
            delivery_address='Тестовая улица, 10',
            status=Order.Status.NEW,
            total_price=1000,
            subtotal=1000
        )

    def setUp(self):
        self.client = APIClient()

        self.client.force_authenticate(
            user=self.customer
        )

        self.url = (
            f'/api/orders/{self.order.id}/messages/'
        )

        # Создаём временное хранилище для тестовых фото
        self.temp_dir = TemporaryDirectory() # Временная папка для тестовых файлов
        self.addCleanup(self.temp_dir.cleanup) # Очистка ресурсов после теста

        image_field = OrderMessage._meta.get_field('image')

        # Запоминаем настоящее хранилище
        original_storage = image_field.storage

        # После теста обязательно восстанавливаем его
        self.addCleanup(
            setattr,
            image_field,
            'storage',
            original_storage
        )

        # Тестовые фотографии не попадут
        # в настоящее хранилище пользователей
        image_field.storage = FileSystemStorage(
            location=self.temp_dir.name
        )

    def create_image(self):
        """Создаём тестовую фотографию в оперативной памяти."""

        buffer = BytesIO()

        #Image.new() - Создание тестовой фотографии
        Image.new(
            'RGB',
            (100, 100),
            color='green'
        ).save(buffer, format='JPEG')

        # SimpleUploadedFile - Имитация загрузки файла пользователем
        return SimpleUploadedFile(
            'test.jpg',
            buffer.getvalue(),
            content_type='image/jpeg'
        )

    def send_text(self, text='Тестовое сообщение'):
        """Вспомогательный метод отправки текста."""

        return self.client.post(
            self.url,
            {'text': text},
            format='json'
        )

    # 1. Покупатель отправляет сообщение
    def test_customer_can_send_message(self):
        response = self.send_text()

        self.assertEqual(response.status_code, 201)

        message = OrderMessage.objects.get()

        self.assertEqual(message.sender, self.customer)
        self.assertEqual(message.order, self.order)
        self.assertEqual(
            message.text,
            'Тестовое сообщение'
        )

    # 2. Повар может ответить покупателю
    def test_cook_can_send_message(self):
        self.client.force_authenticate(user=self.cook)

        response = self.send_text('Ответ повара')

        self.assertEqual(response.status_code, 201)

        message = OrderMessage.objects.get()
        self.assertEqual(message.sender, self.cook)

    # 3. Покупатель получает переписку
    def test_customer_can_read_messages(self):
        self.send_text('Первое сообщение')
        self.send_text('Второе сообщение')

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

        # Проверяем хронологический порядок
        self.assertEqual(
            response.data[0]['text'],
            'Первое сообщение'
        )

        self.assertEqual(
            response.data[1]['text'],
            'Второе сообщение'
        )

    # 4. Посторонний покупатель не читает чужой чат
    def test_other_customer_cannot_read_chat(self):
        self.send_text()

        self.client.force_authenticate(
            user=self.other_customer
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    # 5. Посторонний покупатель не отправляет сообщения
    def test_other_customer_cannot_send_message(self):
        self.client.force_authenticate(
            user=self.other_customer
        )

        response = self.send_text()

        self.assertEqual(response.status_code, 403)

        # Сообщение не должно попасть в БД
        self.assertEqual(OrderMessage.objects.count(), 0)

    # 6. Администратор читает переписку
    def test_admin_can_read_chat(self):
        self.send_text()

        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    # 7. Администратор не участвует в переписке
    def test_admin_cannot_send_message(self):
        self.client.force_authenticate(user=self.admin)

        response = self.send_text()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(OrderMessage.objects.count(), 0)

    # 8. Запрещаем пустые сообщения
    def test_empty_message_returns_400(self):
        response = self.send_text('   ')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(OrderMessage.objects.count(), 0)

    # 9. Проверяем отправку фотографии без текста
    def test_upload_image(self):
        response = self.client.post(
            self.url,
            {'image': self.create_image()},
            format='multipart'
        )

        self.assertEqual(response.status_code, 201)
        self.assertIsNotNone(response.data['image_url'])

        message = OrderMessage.objects.get()

        self.assertTrue(bool(message.image))

        # Проверяем существование самого файла
        self.assertTrue(
            message.image.storage.exists(
                message.image.name
            )
        )

    # 10. Проверяем получение фотографии
    def test_customer_can_download_image(self):
        upload = self.client.post(
            self.url,
            {'image': self.create_image()},
            format='multipart'
        )

        self.assertEqual(upload.status_code, 201)

        response = self.client.get(
            upload.data['image_url']
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response['Content-Type'],
            'image/jpeg'
        )

        self.assertIn(
            'no-store',
            response['Cache-Control']
        )

        # Читаем содержимое потокового ответа.
        # Тестовый клиент Django самостоятельно закроет файл.
        image_content = b''.join(response.streaming_content)

        # Проверяем, что получили непустое изображение
        self.assertTrue(image_content)

    # 11. Посторонний покупатель не получает фото
    def test_other_customer_cannot_download_image(self):
        upload = self.client.post(
            self.url,
            {'image': self.create_image()},
            format='multipart'
        )

        self.assertEqual(upload.status_code, 201)

        self.client.force_authenticate(
            user=self.other_customer
        )

        response = self.client.get(
            upload.data['image_url']
        )

        self.assertEqual(response.status_code, 403)

    # 12. Без JWT чат и фото недоступны
    def test_unauthenticated_access(self):
        upload = self.client.post(
            self.url,
            {'image': self.create_image()},
            format='multipart'
        )

        self.assertEqual(upload.status_code, 201)

        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

        response = self.send_text()
        self.assertEqual(response.status_code, 401)

        response = self.client.get(
            upload.data['image_url']
        )

        self.assertEqual(response.status_code, 401)

    # 13. У текстового сообщения нет фотографии
    def test_missing_image_returns_404(self):
        message = self.send_text()

        self.assertEqual(message.status_code, 201)

        response = self.client.get(
            f"/api/messaging/{message.data['id']}/image/"
        )

        self.assertEqual(response.status_code, 404)

    # 14. Запрещаем загружать обычные текстовые файлы
    def test_invalid_image_returns_400(self):
        invalid_file = SimpleUploadedFile(
            'fake.jpg',
            b'This is not an image',
            content_type='image/jpeg'
        )

        response = self.client.post(
            self.url,
            {'image': invalid_file},
            format='multipart'
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(OrderMessage.objects.count(), 0)

    # 15. Запрещаем подмену отправителя
    def test_sender_cannot_be_forged(self):
        response = self.client.post(
            self.url,
            {
                'text': 'Проверка отправителя',
                'sender': self.cook.id
            },
            format='json'
        )

        self.assertEqual(response.status_code, 201)

        message = OrderMessage.objects.get()

        # Django использует request.user,
        # а не переданный клиентом ID
        self.assertEqual(message.sender, self.customer)

    # 16. Защищаем заказ с перепиской от удаления
    def test_order_with_messages_cannot_be_deleted(self):

        # Создаём сообщение в чате
        response = self.send_text()

        self.assertEqual(response.status_code, 201)

        # Пытаемся удалить заказ непосредственно через ORM.
        # Ожидаем, что Django запретит удаление.
        # assertRaises() проверяет, что при выполнении операции возникает именно указанное исключение
        with self.assertRaises(ProtectedError):
            self.order.delete()

        # Проверяем, что заказ сохранился
        self.assertTrue(
            Order.objects.filter(
                pk=self.order.id
            ).exists()
        )

        # Проверяем, что переписка сохранилась
        self.assertEqual(
            OrderMessage.objects.filter(
                order=self.order
            ).count(),
            1
        )

