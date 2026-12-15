from rest_framework import serializers
from .models import Restaurant, MenuCategory, MenuItem, RestaurantHours

class RestaurantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Restaurant
        read_only_fields = ['owner','is_featured','status','average_rating','total_reviews','total_orders','commission_rate']
        fields = '__all__'

class MenuCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuCategory
        fields = '__all__'

class MenuItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    price = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=__import__('decimal').Decimal('0.01'))
    def validate(self, attrs):
        restaurant = attrs.get('restaurant', getattr(self.instance, 'restaurant', None))
        category = attrs.get('category', getattr(self.instance, 'category', None))
        if not category or category.restaurant_id != restaurant.id:
            raise serializers.ValidationError('Invalid category.')
        return attrs

    class Meta:
        model = MenuItem
        fields = '__all__'

class RestaurantHoursSerializer(serializers.ModelSerializer):
    class Meta:
        model = RestaurantHours
        fields = '__all__'
