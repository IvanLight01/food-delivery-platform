
from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsOwnerOrStaff(BasePermission):
    """
    Клиент может просматривать свои заказы.
    Клиент может изменять свой заказ только в статусе NEW.
    Повар и администратор могут просматривать все заказы.
    Изменять статус могут только повар и администратор.
    """

    def has_permission(self, request, view):
        user = request.user

        # Неавторизованные пользователи не допускаются
        if not user or not user.is_authenticated:
            return False

        # Изменение статуса доступно только персоналу
        if view.action == 'change_status':
            return (
                user.role in ('COOK', 'ADMIN')
                or user.is_superuser
            )

        return True

    def has_object_permission(self, request, view, obj):
        #print("=== ПРОВЕРКА ПРАВ ===")
        #print("Пользователь:", request.user.username)
        #print("Действие:", view.action)
        #print("Статус заказа:", obj.status)


        user = request.user

        is_staff = (
            user.role in ('COOK', 'ADMIN')
            or user.is_superuser
        )

        # После подтверждения заказ нельзя редактировать или удалять через API.
        # Для отмены существует отдельное действие cancel.
        # Физически удалять оформленные заказы запрещено
        if view.action == 'destroy':
            return False

        # Редактирование доступно только до подтверждения заказа
        # Покупатель может редактировать только собственный новый заказ
        if view.action in ('update', 'partial_update'):
            return obj.customer_id == user.id and obj.status == 'NEW'

        # Повар и администратор имеют доступ к заказам
        if is_staff:
            return True

        # Клиент может работать только со своим заказом
        if obj.customer_id != user.id:
            return False

        # Просмотр собственного заказа разрешён
        if request.method in SAFE_METHODS:
            return True

        # Изменение статуса клиенту запрещено
        if view.action == 'change_status':
            return False

        # Покупатель может отменить свой заказ
        # или подтвердить его получение
        if view.action in ('cancel', 'confirm_receipt'):
            return True
        # Все остальные действия запрещены
        return False

