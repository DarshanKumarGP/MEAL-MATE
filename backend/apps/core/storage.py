from uuid import uuid4
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from PIL import Image
from .models import UploadedImage


class DatabaseStorage(Storage):
    def _save(self, name, content):
        if content.size > 4 * 1024 * 1024:
            raise ValidationError('Images must be at most 4 MB.')
        content.seek(0)
        fmt = Image.open(content).format
        if fmt not in ('JPEG','PNG','WEBP'):
            raise ValidationError('Use JPEG, PNG or WebP.')
        name = 'uploads/' + uuid4().hex + '.' + fmt.lower()
        content.seek(0)
        UploadedImage.objects.create(name=name, data=content.read())
        return name

    def _open(self, name, mode='rb'):
        if name.startswith('uploads/'):
            return ContentFile(bytes(UploadedImage.objects.get(name=name).data), name=name)
        path = (settings.MEDIA_ROOT / name).resolve()
        if not path.is_relative_to(settings.MEDIA_ROOT) or not path.is_file():
            raise FileNotFoundError
        return path.open('rb')

    def exists(self, name):
        return UploadedImage.objects.filter(name=name).exists() if name.startswith('uploads/') else (settings.MEDIA_ROOT / name).is_file()

    def size(self, name):
        with self._open(name) as f:
            return f.seek(0, 2)

    def url(self, name):
        return settings.MEDIA_URL + name


def media(request, name):
    try:
        response = FileResponse(DatabaseStorage().open(name), filename=name.split('/')[-1])
    except (FileNotFoundError, UploadedImage.DoesNotExist):
        raise Http404
    response['Cache-Control'] = 'public, max-age=86400'
    return response
