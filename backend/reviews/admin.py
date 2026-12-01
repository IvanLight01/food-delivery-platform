from django.contrib import admin
from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):

    # Колонки в списке отзывов
    list_display = (
        'id',
        'product',
        'customer',
        'rating',
        'is_active',
        'created_at',
    )

    # Фильтрация отзывов
    list_filter = (
        'rating',
        'is_active',
        'created_at',
    )

    # Поиск по блюду, покупателю и тексту отзыва
    search_fields = (
        'product__name',
        'customer__username',
        'comment',
    )

    # Управление видимостью прямо из списка
    list_editable = ('is_active',)

    # Защищаем оригинальные данные отзыва
    readonly_fields = (
        'customer',
        'product',
        'rating',
        'comment',
        'created_at',
        'updated_at',
    )

    # Запрещаем ручное создание отзывов
    def has_add_permission(self, request):
        return False

    # Запрещаем физическое удаление отзывов
    def has_delete_permission(self, request, obj=None):
        return False
