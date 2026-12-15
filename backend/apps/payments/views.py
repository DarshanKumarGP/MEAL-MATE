from django.db import transaction
from django.shortcuts import get_object_or_404
from apps.orders.views import record_status
from apps.orders.models import CartItem

def gateway():
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

import razorpay
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.utils import timezone
import json
import hmac
import hashlib
import logging

from .models import Payment, PaymentWebhook, Refund, PaymentMethod, Transaction
from .serializers import PaymentSerializer, PaymentWebhookSerializer, RefundSerializer, PaymentMethodSerializer, TransactionSerializer
from apps.orders.models import Order

logger = logging.getLogger(__name__)

class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Payment.objects.filter(customer=self.request.user)
    
    @action(detail=False, methods=['post'])
    @transaction.atomic
    def create_razorpay_order(self, request):
        order = get_object_or_404(Order.objects.select_for_update(),pk=request.data.get('order_id'),
            customer=request.user, payment_method='RAZORPAY', payment_status='PENDING')
        if not settings.RAZORPAY_ENABLED:
            return Response({'detail':'Online payment unavailable.'},status=503)
        amount = int(order.final_amount * 100)
        payment = Payment.objects.filter(order=order).first()
        if not payment:
            try:
                result = gateway().order.create({'amount':amount, 'currency':'INR','receipt':order.order_number})
            except Exception:
                return Response({'detail':'Payment provider unavailable. Try again.'},status=502)
            payment = Payment.objects.create(order=order,customer=request.user,
                razorpay_order_id=result['id'],amount=order.final_amount)
        return Response({'razorpay_order_id':payment.razorpay_order_id, 'amount':amount,
                         'currency':'INR', 'key_id':settings.RAZORPAY_KEY_ID})

    @action(detail=False, methods=['post'])
    @transaction.atomic
    def verify_payment(self, request):
        data = {k: request.data.get(k) for k in ('razorpay_order_id','razorpay_payment_id','razorpay_signature')}
        if not all(data.values()) or not settings.RAZORPAY_ENABLED:
            return Response({'detail':'Missing payment data.'},status=400)
        payment = get_object_or_404(Payment.objects.select_for_update(),customer=request.user,
                                    razorpay_order_id=data['razorpay_order_id'])
        client = gateway()
        try:
            client.utility.verify_payment_signature(data)
            result = client.payment.fetch(data['razorpay_payment_id'])
        except Exception:
            return Response({'detail':'Could not verify payment.'},status=400)
        if (result['order_id'] != payment.razorpay_order_id or result['currency'] != 'INR'
                or result['amount'] != int(payment.order.final_amount * 100)
                or result['status'] != 'captured' or result['id'] != data['razorpay_payment_id']):
            return Response({'detail':'Payment is not captured for this order.'},status=400)
        if payment.status != 'CAPTURED':
            payment.razorpay_payment_id = result['id']
            payment.status = 'CAPTURED'
            payment.captured_at = timezone.now()
            payment.save()
            order = payment.order
            order.payment_status, order.status = 'PAID','CONFIRMED'
            order.save()
            record_status(order,request.user)
            Transaction.objects.create(user=request.user,transaction_type='PAYMENT',amount=payment.amount,
                description=f'Payment for #{order.order_number}',payment=payment,order=order)
            for line in order.items.all():
                CartItem.objects.filter(cart__user=request.user,menu_item=line.menu_item,
                    quantity=line.quantity,updated_at__lte=order.created_at).delete()
        return Response({'status':'success','order_id':payment.order_id})

class PaymentWebhookViewSet(viewsets.ReadOnlyModelViewSet):
    def get_queryset(self):
        return PaymentWebhook.objects.all() if self.request.user.is_staff else PaymentWebhook.objects.none()
    serializer_class = PaymentWebhookSerializer
    permission_classes = [IsAuthenticated]

class RefundViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RefundSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        user_payments = Payment.objects.filter(customer=self.request.user)
        return Refund.objects.filter(payment__in=user_payments)

class PaymentMethodViewSet(viewsets.ModelViewSet):
    serializer_class = PaymentMethodSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return PaymentMethod.objects.filter(customer=self.request.user)
    
    def perform_create(self, serializer):
        serializer.save(customer=self.request.user)

class TransactionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TransactionSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Transaction.objects.filter(user=self.request.user).order_by('-created_at')
