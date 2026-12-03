from django.conf import settings
from django.core.files.storage import FileSystemStorage


def get_private_storage():
    """Возвращаем закрытое файловое хранилище."""

    return FileSystemStorage(
        location=settings.PRIVATE_MEDIA_ROOT
    )