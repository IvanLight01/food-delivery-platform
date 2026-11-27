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

# Показываем заказы в Django Admin
@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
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