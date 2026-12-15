"""
URL configuration for mealmate_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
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
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView

urlpatterns = [
    # Admin and API routes MUST come FIRST
    path('admin/', admin.site.urls),
    path('api/core/', include('apps.core.urls')),
    path('api/auth/', include('apps.authentication.urls')),
    path('api/restaurants/', include('apps.restaurants.urls')),
    path('api/orders/', include('apps.orders.urls')),
    path('api/payments/', include('apps.payments.urls')),
    path('api/notifications/', include('apps.notifications.urls')),
]

from django.http import JsonResponse, FileResponse, Http404
from django.db import connection
from apps.core.storage import media

def health(request):
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
    return JsonResponse({'status': 'ok', 'release': 'neon-1'})

def client_file(request, name):
    path = settings.CLIENT_DIR / name
    if not path.is_file():
        raise Http404
    return FileResponse(path.open('rb'))

urlpatterns += [
    path('health/', health),
    path('api/config/', lambda request: JsonResponse({'razorpay':settings.RAZORPAY_ENABLED})),
    path('media/<path:name>', media),
    re_path(r'^(?P<name>favicon\.ico|manifest\.json|logo192\.png|logo512\.png|robots\.txt)$', client_file),
    re_path(r'^(?!(api|admin|media|static)(/|$))[^.]*$', TemplateView.as_view(template_name='index.html')),
]
