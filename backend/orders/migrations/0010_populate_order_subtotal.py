from django.db import migrations
from django.db.models import F


def populate_order_subtotal(apps, schema_editor):
    # Получаем историческую версию модели Order
    Order = apps.get_model('orders', 'Order')

    # Переносим стоимость старых заказов
    # в новое поле subtotal
    Order.objects.filter(
        promo_code__isnull=True,
        discount_amount=0
    ).update(
        subtotal=F('total_price')
    )


class Migration(migrations.Migration):

    dependencies = [
        (
            'orders',
            '0009_order_discount_amount_order_promo_code_and_more'
        ),
    ]

    # RunPython() - Выполняет Python-функцию при миграции
    # RunPython.noop - Не выполняет дополнительных действий при обратной миграции
    operations = [
        migrations.RunPython(
            populate_order_subtotal,
            migrations.RunPython.noop
        ),
    ]