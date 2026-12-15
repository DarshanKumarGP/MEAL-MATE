from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets, mixins
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError, PermissionDenied
from apps.core.models import Address, User
from apps.restaurants.models import Restaurant
from apps.notifications.models import Notification, OrderStatusUpdate
from .models import Cart, CartItem, Order, OrderItem, OrderStatusHistory, Review
from .serializers import (CartSerializer, CartItemSerializer, OrderSerializer,
                          OrderItemSerializer, OrderStatusHistorySerializer, ReviewSerializer)


class CartViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CartSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Cart.objects.filter(user=self.request.user)


class CartItemViewSet(viewsets.ModelViewSet):
    serializer_class = CartItemSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return CartItem.objects.filter(cart__user=self.request.user).select_related('menu_item__restaurant')

    @transaction.atomic
    def perform_create(self, serializer):
        user = User.objects.select_for_update().get(pk=self.request.user.pk)
        item = serializer.validated_data['menu_item']
        if not item.is_available or item.restaurant.status != 'ACTIVE':
            raise ValidationError({'detail':'This dish is unavailable.'})
        cart, _ = Cart.objects.get_or_create(user=user)
        if cart.items.exclude(menu_item__restaurant=item.restaurant).exists():
            raise ValidationError({'detail':'Please check out or clear your cart before switching restaurants.'})
        line = cart.items.filter(menu_item=item).first()
        if line:
            line.quantity += serializer.validated_data['quantity']
            if line.quantity > 99:
                raise ValidationError({'detail':'Maximum quantity is 99.'})
            line.save()
            serializer.instance = line
        else:
            serializer.save(cart=cart, unit_price=item.price)

    def perform_update(self, serializer):
        if serializer.validated_data.get('menu_item',serializer.instance.menu_item) != serializer.instance.menu_item:
            raise ValidationError('Cannot replace the dish.')
        serializer.save()


def record_status(order, actor):
    OrderStatusHistory.objects.create(order=order, status=order.status, changed_by=actor)
    msg = f'Order #{order.order_number} · {order.get_status_display()}'
    OrderStatusUpdate.objects.create(user=order.customer, order_id=order.pk, status=order.status, message=msg)
    Notification.objects.create(user=order.customer, title='Order update', message=msg, type='ORDER')


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        params = self.request.query_params
        orders = Order.objects.select_related('customer','restaurant').prefetch_related('items__menu_item__category')
        if 'restaurant' in params:
            orders = orders.filter(restaurant_id=params['restaurant'])
            if not user.is_staff:
                orders = orders.filter(restaurant__owner=user)
            orders = orders.filter(Q(payment_method='COD') | Q(payment_status='PAID'))
        elif self.kwargs.get('pk'):
            if not user.is_staff:
                orders = orders.filter(Q(customer=user) | Q(restaurant__owner=user))
        else:
            orders = orders.filter(customer=user)
        if params.get('status'):
            orders = orders.filter(status__in=params['status'].split(','))
        return orders

    @transaction.atomic
    def create(self, request):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        lines = list(CartItem.objects.select_for_update().filter(cart__user=user).select_related('menu_item__restaurant'))
        if not lines:
            raise ValidationError({'detail':'Your cart is empty.'})
        restaurant = lines[0].menu_item.restaurant
        if restaurant.status != 'ACTIVE' or any(l.menu_item.restaurant_id != restaurant.pk or
                not l.menu_item.is_available or l.unit_price != l.menu_item.price for l in lines):
            raise ValidationError({'detail':'The menu changed. Remove unavailable or repriced items and try again.'})
        address = get_object_or_404(Address, user=user, pk=request.data.get('address_id'))
        method = request.data.get('payment_method')
        if method not in ('COD','RAZORPAY') or (method == 'RAZORPAY' and not settings.RAZORPAY_ENABLED):
            raise ValidationError({'detail':'Payment method unavailable.'})
        subtotal = sum(line.subtotal for line in lines)
        promo = {'SAVE10':10,'FIRST20':20,'WELCOME15':15}.get(request.data.get('promo_code'),0)
        def percentage(rate):
            return (subtotal * rate / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        order = Order.objects.create(customer=user,restaurant=restaurant,total_amount=subtotal,
            delivery_fee=restaurant.delivery_fee,tax_amount=percentage(5),discount_amount=percentage(promo),
            payment_method=method,delivery_phone=user.phone or '',
            delivery_address={k:getattr(address,k) for k in ['address_type','address_line_1','address_line_2',
                              'city','state','postal_code','landmark']})
        OrderItem.objects.bulk_create([OrderItem(order=order,menu_item=l.menu_item,
            quantity=l.quantity,unit_price=l.unit_price,special_instructions=l.special_instructions) for l in lines])
        record_status(order, user)
        if method == 'COD':
            CartItem.objects.filter(pk__in=[l.pk for l in lines]).delete()
        return Response(self.get_serializer(order).data, status=201)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reorder(self, request, pk=None):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        order = get_object_or_404(Order, pk=pk, customer=user, restaurant__status='ACTIVE')
        cart, _ = Cart.objects.get_or_create(user=user)
        if cart.items.exists():
            raise ValidationError({'detail':'Please clear your cart before reordering.'})
        for line in order.items.select_related('menu_item'):
            if not line.menu_item.is_available:
                raise ValidationError({'detail':f'{line.menu_item.name} is currently unavailable.'})
            CartItem.objects.create(cart=cart,menu_item=line.menu_item,quantity=line.quantity,
                                    unit_price=line.menu_item.price,special_instructions=line.special_instructions)
        return Response({'status':'added'})

    @transaction.atomic
    def partial_update(self,request,pk=None):
        order = get_object_or_404(Order.objects.select_for_update(),pk=pk)
        if not request.user.is_staff and order.restaurant.owner_id != request.user.pk:
            raise PermissionDenied()
        flow = ['PENDING','CONFIRMED','PREPARING','READY','OUT_FOR_DELIVERY','DELIVERED']
        target = request.data.get('status')
        if order.status not in flow[:-1] or target != flow[flow.index(order.status)+1]:
            raise ValidationError('Invalid status transition.')
        if order.payment_method != 'COD' and order.payment_status != 'PAID':
            raise ValidationError('Awaiting payment.')
        order.status = target
        if target == 'DELIVERED':
            order.actual_delivery_time = timezone.now()
            order.payment_status = 'PAID'
        order.save()
        record_status(order, request.user)
        return Response(self.get_serializer(order).data)


class OrderItemViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderItemSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['order']

    def get_queryset(self):
        return OrderItem.objects.filter(order__customer=self.request.user).select_related('menu_item')


class OrderStatusHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrderStatusHistorySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['order']

    def get_queryset(self):
        return OrderStatusHistory.objects.filter(order__customer=self.request.user)


class ReviewViewSet(mixins.CreateModelMixin,viewsets.ReadOnlyModelViewSet):
    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['restaurant']

    def get_queryset(self):
        return Review.objects.select_related('customer').all()

    @transaction.atomic
    def perform_create(self, serializer):
        data = serializer.validated_data
        restaurant = Restaurant.objects.select_for_update().get(pk=data['restaurant'].pk)
        order = data.get('order')
        if not order or order.customer != self.request.user or order.restaurant != restaurant or order.status != 'DELIVERED':
            raise ValidationError({'detail':'Only delivered orders can be reviewed.'})
        if Review.objects.filter(order=order).exists():
            raise ValidationError({'detail':'You already reviewed this order.'})
        serializer.save(customer=self.request.user)
        stats = restaurant.reviews.aggregate(avg=Avg('rating'), count=Count('id'))
        restaurant.average_rating, restaurant.total_reviews = stats['avg'], stats['count']
        restaurant.save()
