import json
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import transaction
from apps.core.models import User
from apps.restaurants.models import Restaurant, MenuCategory, MenuItem

class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **kwargs):
        password = os.getenv('INITIAL_ADMIN_PASSWORD')
        if password and not User.objects.filter(is_superuser=True).exists():
            User.objects.create_superuser(username='administrator', email='admin@mealmate.invalid',
                                          password=password, user_type='ADMIN')
        if Restaurant.objects.exists():
            return
        owner = User.objects.filter(is_superuser=True).first() or User.objects.create_user(
            username='catalog', email='catalog@mealmate.invalid', password=None, user_type='RESTAURANT_OWNER')
        data = json.loads((settings.BASE_DIR / 'catalog.json').read_text(encoding='utf8'))
        restaurants, categories = {}, {}
        for r in data['restaurants']:
            pk = r.pop('id')
            restaurants[pk] = Restaurant.objects.create(owner=owner, email=f'kitchen{pk}@example.invalid',
                phone='', address_line_1=r['city'], postal_code='', **r)
        for c in data['menu_categories']:
            pk = c.pop('id')
            categories[pk] = MenuCategory.objects.create(restaurant=restaurants[c.pop('restaurant_id')], **c)
        for item in data['menu_items']:
            item.pop('id')
            MenuItem.objects.create(restaurant=restaurants[item.pop('restaurant_id')],
                category=categories[item.pop('category_id')], **item)
