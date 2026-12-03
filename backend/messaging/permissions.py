def can_access_order_chat(user, order):
    """Проверяем право пользователя на доступ к чату."""

    # Неавторизованные пользователи не имеют доступа
    if not user.is_authenticated:
        return False

    # Администратор может просматривать переписку
    # по любому заказу
    if user.is_superuser or user.role == 'ADMIN':
        return True

    # Повар работает с заказами общего меню
    if user.role == 'COOK':
        return True

    # Покупатель может открыть только свой заказ
    if user.role == 'CUSTOMER':
        return order.customer_id == user.id

    # Всем остальным запрещаем доступ
    return False


def can_send_order_message(user, order):
    """Проверяем право на отправку сообщения."""

    # Сначала проверяем доступ к самому заказу
    if not can_access_order_chat(user, order):
        return False

    # Администратор только просматривает переписку
    if user.is_superuser or user.role == 'ADMIN':
        return False

    # Переписка ведётся между покупателем и поваром
    return user.role in ('CUSTOMER', 'COOK')