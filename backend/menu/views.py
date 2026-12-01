
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .permissions import IsCookOrAdminOrReadOnly

from .models import Category, Product
from .serializers import CategorySerializer, ProductSerializer
from django.db.models import Avg, Count, Q


class CategoryViewSet(viewsets.ModelViewSet): # ModelViewSet добавляет операции создания, редактирования и удаления

    serializer_class = CategorySerializer # Сериализатор для преобразования данных в JSON
    permission_classes = [IsCookOrAdminOrReadOnly] # Читать могут все, изменять — повар и администратор

    def get_queryset(self):
        """Определяем, какие категории видит пользователь."""

        user = self.request.user

        # Повар и администратор видят все категории
        if user.is_authenticated:
            if user.role in ('COOK', 'ADMIN') or user.is_superuser:
                return Category.objects.all()

        # Покупатель и гость видят только активные категории
        return Category.objects.filter(is_active=True)




class ProductViewSet(viewsets.ModelViewSet):

    serializer_class = ProductSerializer
    permission_classes = [IsCookOrAdminOrReadOnly]

    def get_queryset(self):
        """Определяем, какие блюда доступны пользователю."""

        user = self.request.user

        # Рассчитываем рейтинг и количество активных отзывов
        queryset = Product.objects.annotate( #annotate() - Добавляет вычисляемые значения каждому объекту выборки
            average_rating=Avg( #Avg() - Рассчитывает среднюю оценку
                'reviews__rating',
                filter=Q(reviews__is_active=True)
            ),
            reviews_count=Count( # Count()-Подсчитывает отзывы
                'reviews',
                filter=Q(reviews__is_active=True) # Q()-Задаёт условие фильтрации
            )
        )

        # Повар и администратор видят все блюда
        if user.is_authenticated:
            if user.role in ('COOK', 'ADMIN') or user.is_superuser:
                return queryset

        # Покупатели и гости видят только активные блюда
        return queryset.filter(
            is_active=True,
            category__is_active=True
        )

    @action(detail=False, methods=['get'])
    def expensive(self, request):
        expensive_products = self.get_queryset().filter(price__gte=1000)
        serializer = self.get_serializer(expensive_products, many=True)
        return Response(serializer.data)