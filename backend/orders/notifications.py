from django.core.mail import send_mail
from django.contrib.auth import get_user_model

User = get_user_model()


# Уведомляем поваров о новом заказе
def notify_cooks_about_order(order):

    # Получаем активных пользователей с ролью повара
    recipients = User.objects.filter(
        role='COOK',
        is_active=True
    ).exclude(email='').values_list('email', flat=True)

    # Формируем тему письма
    subject = f'Новый заказ №{order.id}'

    # Формируем содержание письма
    message = (
        f'Поступил новый заказ №{order.id}.\n'
        f'Стоимость: {order.total_price} руб.\n'
        f'Откройте панель управления заказами.'
    )

    # Отправляем уведомление каждому повару
    for email in recipients:
        send_mail(
            subject=subject,
            message=message,
            from_email=None,
            recipient_list=[email],
        )