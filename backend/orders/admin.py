from django.contrib import admin
from .models import Order, OrderItem, PickupLocation

# Управление точками самовывоза через Django Admin
@admin.register(PickupLocation)
class PickupLocationAdmin(admin.ModelAdmin):
    # Колонки в списке точек выдачи
    list_display = ('id', 'name', 'owner', 'address', 'is_active')

    # Фильтр по активности
    list_filter = ('is_active',)

    # Поиск по названию и адресу
    search_fields = ('name', 'address', 'owner__username')


# Отображение состава заказа
# admin.TabularInline - Отображает связанные записи в виде таблицы
class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False

    # Запрещаем добавление позиций
    def has_add_permission(self, request, obj=None):
        return False

    # Запрещаем редактирование позиций
    def has_change_permission(self, request, obj=None):
        return False

# Показываем заказы в Django Admin
@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):

    # Отображаем состав заказа
    inlines = [OrderItemInline]
    # Запрещаем изменение итоговой стоимости
    readonly_fields = ('total_price',)

    # Колонки в списке заказов
    list_display = (
        'id',
        'customer',
        'fulfillment_method',
        'status',
        'total_price',
        'created_at',
    )

    # Фильтры справа
    list_filter = ('fulfillment_method', 'status')

    # Поиск по клиенту и адресу доставки
    search_fields = ('customer__username', 'delivery_address')

    # Поля, доступные только для чтения
    readonly_fields = ('total_price',)

    # Запрещаем ручное создание заказов
    def has_add_permission(self, request):
        return False

    # Запрещаем редактирование позиций заказа
    def has_change_permission(self, request, obj=None):
        return False

    # Запрещаем физическое удаление заказов
    def has_delete_permission(self, request, obj=None):
        return False

    # Запрещаем прямое редактирование заказа
    def has_change_permission(self, request, obj=None):
        return False