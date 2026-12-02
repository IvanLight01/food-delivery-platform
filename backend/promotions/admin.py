from django.contrib import admin
from .models import PromoCode


@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):

    # Колонки в общей таблице промокодов
    list_display = (
        'code',
        'discount_percent',
        'min_order_amount',
        'valid_from',
        'valid_until',
        'max_uses',
        'used_count',
        'is_active',
    )

    # Фильтрация промокодов
    list_filter = (
        'is_active',
        'valid_from',
        'valid_until',
    )

    # Поиск по коду
    search_fields = ('code',)

    # Включение и отключение прямо из таблицы
    list_editable = ('is_active',)

    # Эти значения устанавливает только сервер
    readonly_fields = (
        'used_count',
        'created_at',
    )

    # Сортировка по дате создания
    ordering = ('-created_at',)

    # Сохраняем историю промокодов
    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        """Защищаем счётчик от перезаписи."""

        if change:
            # Получаем только изменённые поля формы
            changed_fields = [
                field for field in form.changed_data
                if field not in ('used_count', 'created_at')
            ]

            # Сохраняем только изменённые поля,
            # не затрагивая счётчик применений
            if changed_fields:
                obj.save(update_fields=changed_fields)

        else:
            # При создании нового промокода
            # сохраняем объект обычным способом
            super().save_model(request, obj, form, change)
