from django.shortcuts import render
from rest_framework import viewsets, mixins, serializers
from django.db import IntegrityError, transaction

from .models import Review
from .serializers import ReviewSerializer
from .permissions import ReviewPermission


class ReviewViewSet(
    mixins.ListModelMixin, # Получение списка отзывов
    mixins.RetrieveModelMixin, # Получение одного отзыва
    mixins.CreateModelMixin, # Создание отзыва
    mixins.UpdateModelMixin,# Редактирование отзыва
    viewsets.GenericViewSet
):
    serializer_class = ReviewSerializer
    permission_classes = [ReviewPermission]

    def get_queryset(self):

        # Показываем только активные отзывы
        queryset = Review.objects.filter(
            is_active=True
        ).select_related('customer', 'product')

        # Получаем ID блюда из параметров запроса
        product_id = self.request.query_params.get('product') # query_params	Получение параметров из URL

        # Фильтруем отзывы по конкретному блюду
        if product_id is not None:
            try:
                product_id = int(product_id)
            except ValueError:
                raise serializers.ValidationError({
                    'product': 'Некорректный ID блюда.'
                })

            queryset = queryset.filter(product_id=product_id)

        return queryset

    def perform_create(self, serializer):

        # Автор отзыва определяется сервером
        try:
            with transaction.atomic():
                serializer.save(customer=self.request.user)

        except IntegrityError: # Обработка нарушения ограничений БД
            raise serializers.ValidationError(
                'Не удалось сохранить отзыв. Возможно, он уже существует.'
            )
