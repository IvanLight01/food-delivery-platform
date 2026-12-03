import json
from decimal import Decimal
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from menu.models import Category, Product


class Command(BaseCommand):
    help = 'Загрузка демонстрационного меню Food Platform'

    def add_arguments(self, parser):
        # Режим проверки без изменения базы данных
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Проверить данные без сохранения в БД'
        )

    def handle(self, *args, **options):
        # Определяем путь к папке seed_data
        base_dir = Path(__file__).resolve().parents[2]
        seed_dir = base_dir / 'seed_data'

        json_path = seed_dir / 'products.json'
        images_dir = seed_dir / 'images'

        dry_run = options['dry_run']

        # Проверяем наличие JSON-файла
        if not json_path.exists():
            raise CommandError('Файл products.json не найден')

        # Загружаем JSON и обрабатываем ошибки формата
        try:
            with json_path.open('r', encoding='utf-8-sig') as file:
                products = json.load(file)

        except json.JSONDecodeError as error:
            raise CommandError(
                f'Некорректный JSON: {error}'
            ) from error

        # Проверяем, что список блюд не пустой
        if not isinstance(products, list) or not products:
            raise CommandError(
                'products.json должен содержать непустой список блюд'
            )

        created_count = 0
        updated_count = 0
        missing_images = 0

        # Проверяем отсутствие дубликатов в JSON
        keys = [
            (item['category'], item['name'])
            for item in products
        ]

        if len(keys) != len(set(keys)):
            raise CommandError('В products.json есть дубликаты')

        # Все изменения БД выполняем в одной транзакции
        with transaction.atomic():

            for item in products:

                # Получаем существующую категорию
                # Не создаём категории с ошибочными названиями
                try:
                    category = Category.objects.get(
                        name=item['category'],
                        is_active=True
                    )
                except Category.DoesNotExist:
                    raise CommandError(
                        f"Категория не найдена: {item['category']}"
                    )

                # Ищем существующее блюдо по категории и названию
                try:
                    product = Product.objects.get(
                        category=category,
                        name=item['name']
                    )
                    created = False

                except Product.DoesNotExist:
                    product = Product(
                        category=category,
                        name=item['name']
                    )
                    created = True

                except Product.MultipleObjectsReturned:
                    raise CommandError(
                        f"В БД есть дубликаты: {item['name']}"
                    )

                # Обновляем характеристики блюда
                product.description = item['description']
                product.price = Decimal(item['price'])
                product.weight = item['weight']
                product.unit = item['unit']
                product.servings = item['servings']

                # Приготовление под заказ
                product.quantity = None
                product.is_active = True

                # Проверяем корректность данных модели
                product.full_clean()

                # Путь к фотографии блюда
                image_path = images_dir / item['image']

                if not image_path.is_file():
                    missing_images += 1

                # В режиме проверки ничего не сохраняем
                if not dry_run:

                    # Загружаем фото, если оно отсутствует
                    # или отличается название существующего файла
                    if image_path.is_file() and (
                            not product.image
                            or Path(product.image.name).name != image_path.name
                    ):
                        with image_path.open('rb') as image_file:
                            product.image.save(
                                image_path.name,
                                File(image_file),
                                save=False
                            )

                    # Сохраняем блюдо в PostgreSQL
                    product.save()

                if created:
                    created_count += 1
                    status = 'Новое'
                else:
                    updated_count += 1
                    status = 'Обновление'

                self.stdout.write(
                    f'{status}: {product.name}'
                )

        # Итоговый отчёт
        self.stdout.write('---------------------------')

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    'Режим проверки: БД не изменена'
                )
            )

        self.stdout.write(f'Всего блюд: {len(products)}')
        self.stdout.write(f'Новых: {created_count}')
        self.stdout.write(f'Обновлений: {updated_count}')
        self.stdout.write(f'Отсутствует фото: {missing_images}')

        self.stdout.write(
            self.style.SUCCESS('Команда завершена успешно')
        )