"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView # Автоматическая докумментация АПИ

# Фирменное оформление административной панели
admin.site.site_header = 'Food Platform — управление платформой'
admin.site.site_title = 'Food Platform — администрирование'
admin.site.index_title = 'Панель администратора'

urlpatterns = [
    # OpenAPI-схема: описание всех API-маршрутов
    path('api/schema/', SpectacularAPIView.as_view(),name='schema'),
    # Swagger UI: интерактивная документация в браузере
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'),name='swagger-ui'),
    path('admin/', admin.site.urls),
    path('api/auth/', include('users.urls')),
    path('api/menu/', include('menu.urls')),
    path('api/orders/', include('orders.urls')),
    path('api/reviews/', include('reviews.urls')),
    path('api/promotions/', include('promotions.urls')),
    path('api/', include('messaging.urls')),
]

# Раздаём загруженные фотографии при локальной разработке
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
