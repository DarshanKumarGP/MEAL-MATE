from rest_framework import serializers
from .models import Cart, CartItem, Order, OrderItem, OrderStatusHistory, Review
from .models import Review

class CartSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cart
        fields = '__all__'

class CartItemSerializer(serializers.ModelSerializer):
    delivery_fee = serializers.DecimalField(source='menu_item.restaurant.delivery_fee',max_digits=8,decimal_places=2,read_only=True)
    quantity = serializers.IntegerField(min_value=1,max_value=99,default=1)
    subtotal = serializers.ReadOnlyField()
    menu_item_name = serializers.CharField(source='menu_item.name', read_only=True)
    
    class Meta:
        model = CartItem
        fields = '__all__'
        read_only_fields = ['cart', 'unit_price']

class OrderSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()

    def get_customer(self, obj):
        return {'first_name':obj.customer.first_name,'last_name':obj.customer.last_name}

    def get_items(self, obj):
        return OrderItemSerializer(obj.items.all(), many=True).data

    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)
    restaurant_details = serializers.SerializerMethodField()
    final_amount = serializers.ReadOnlyField()
    
    class Meta:
        model = Order
        fields = '__all__'
        read_only_fields = ['customer', 'restaurant', 'order_number']
    
    def get_restaurant_details(self, obj):
        return {
            'id': obj.restaurant.id,
            'name': obj.restaurant.name,
            'phone': getattr(obj.restaurant, 'phone', ''),
            'cuisine_type': getattr(obj.restaurant, 'cuisine_type', '')
        }

class OrderItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='menu_item.category.name',read_only=True)
    menu_item_name = serializers.CharField(source='menu_item.name', read_only=True)
    menu_item_price = serializers.DecimalField(source='menu_item.price', max_digits=8, decimal_places=2, read_only=True)
    subtotal = serializers.ReadOnlyField()
    
    class Meta:
        model = OrderItem
        fields = '__all__'

class OrderStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = '__all__'

class ReviewSerializer(serializers.ModelSerializer):
    customer = serializers.SerializerMethodField()
    food_rating = serializers.IntegerField(min_value=1,max_value=5,default=5)
    delivery_rating = serializers.IntegerField(min_value=1,max_value=5,default=5)

    class Meta:
        model = Review
        fields = ['id','customer','restaurant','order','rating','food_rating','delivery_rating','comment','created_at','updated_at']
        validators = []

    def get_customer(self, obj):
        return {'first_name': obj.customer.first_name, 'last_name': obj.customer.last_name[:1], 'email': 'Private'}
