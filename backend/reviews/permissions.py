from rest_framework.permissions import BasePermission, SAFE_METHODS


class ReviewPermission(BasePermission):

    def has_permission(self, request, view):

        # Просматривать отзывы могут все, включая гостей
        if request.method in SAFE_METHODS:
            return True

        # Создавать и редактировать отзывы могут покупатели
        return (
            request.user.is_authenticated
            and request.user.role == 'CUSTOMER'
        )

    def has_object_permission(self, request, view, obj):

        # Просмотр отзыва разрешён всем
        if request.method in SAFE_METHODS:
            return True

        # Редактировать отзыв может только его автор
        return obj.customer_id == request.user.id